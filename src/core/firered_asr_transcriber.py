"""FireRedASR2-AED 转写 + FireRedPunc 加标点"""

import os
import torch


class FireRedASR2Transcriber:
    """FireRedASR2-AED 语音转文字 + FireRedPunc 加标点"""

    def __init__(self, model_path: str, language: str = "zh", device: str = "cuda"):
        self.language = language
        self.model_dir = model_path
        self.device = device
        self.feat_extractor = None
        self.model = None
        self.tokenizer = None
        self.punc = None
        self._load_model()
        self._load_punc()

    def _load_model(self):
        try:
            if not os.path.isdir(self.model_dir):
                raise FileNotFoundError(f"模型目录不存在: {self.model_dir}")

            cmvn_path = os.path.join(self.model_dir, "cmvn.ark")
            model_path = os.path.join(self.model_dir, "model.pth.tar")
            dict_path = os.path.join(self.model_dir, "dict.txt")
            spm_model = os.path.join(self.model_dir, "train_bpe1000.model")

            for p in (cmvn_path, model_path, dict_path, spm_model):
                if not os.path.exists(p):
                    raise FileNotFoundError(f"FireRedASR2 必需文件缺失: {p}")

            print(f"FireRedASR2-AED 模型目录: {self.model_dir}")
            print("正在加载 FireRedASR2-AED (1.1B)...")
            print(f"设备: {self.device}")

            from fireredasr.data.asr_feat import ASRFeatExtractor
            from fireredasr.models.fireredasr import load_fireredasr_aed_model
            from fireredasr.tokenizer.aed_tokenizer import ChineseCharEnglishSpmTokenizer

            self.feat_extractor = ASRFeatExtractor(cmvn_path)
            self.model = load_fireredasr_aed_model(model_path)
            self.tokenizer = ChineseCharEnglishSpmTokenizer(dict_path, spm_model)

            if self.device == "cuda" and torch.cuda.is_available():
                self.model.cuda()
            self.model.eval()

            print(f"FireRedASR2-AED 加载完成 (设备: {self.get_device_info()})")

        except Exception as e:
            raise RuntimeError(f"FireRedASR2-AED 加载失败: {e}")

    def _load_punc(self):
        """加载 FireRedPunc（同一 GPU）"""
        try:
            from src.core.firered_punc import FireRedPuncPredictor
            self.punc = FireRedPuncPredictor(
                punc_dir=r"D:\voice_bat_models\FireRedPunc",
                device=self.device,
            )
        except Exception as e:
            print(f"FireRedPunc 加载失败（不带标点）: {e}")
            self.punc = None

    def transcribe(self, audio_path: str) -> str:
        """转写 + 加标点"""
        raw = self._transcribe_raw(audio_path)
        if not raw or not raw.strip():
            return raw
        if self.punc is not None:
            try:
                return self.punc.predict(raw)
            except Exception as e:
                print(f"Punc 推理失败（返回原文）: {e}")
                return raw
        return raw

    def _transcribe_raw(self, audio_path: str) -> str:
        """纯 ASR 转写（无标点）"""
        if not self.model:
            raise RuntimeError("FireRedASR2-AED 模型未加载")
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        try:
            feats, lengths, _ = self.feat_extractor([audio_path])
            if self.device == "cuda" and torch.cuda.is_available():
                feats, lengths = feats.cuda(), lengths.cuda()
            with torch.no_grad():
                hyps = self.model.transcribe(
                    feats, lengths,
                    beam_size=3, nbest=1, decode_max_len=0,
                    softmax_smoothing=1.25, length_penalty=0.6, eos_penalty=1.0,
                )
            for hyp_list in hyps:
                for hyp in hyp_list:
                    ids = [int(i) for i in hyp["yseq"].cpu().tolist()]
                    return self.tokenizer.detokenize(ids).strip()
            return ""
        except Exception as e:
            raise RuntimeError(f"FireRedASR2-AED 转写失败: {e}")

    def get_device_info(self) -> str:
        if self.device == "cuda" and torch.cuda.is_available():
            return f"CUDA ({torch.cuda.get_device_name(0)})"
        return "CPU"
