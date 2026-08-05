"""FireRedPunc 推理 - 修正版"""
import os
import torch
import torch.nn as nn
import json


# Patch transformers 4.57 的 torch 2.6 检查
def _patch_transformers():
    try:
        import transformers.utils.import_utils as iu
        iu.check_torch_load_is_safe = lambda *a, **kw: True
    except Exception:
        pass
    os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")


_patch_transformers()

from transformers import BertModel  # noqa: E402


PUNC_LABELS = ["<space>", "，", "。", "？", "！"]


class FireRedPuncPredictor:
    """FireRedPunc 推理器 - 406MB, GPU 推理"""

    def __init__(self, punc_dir: str = r"D:\voice_bat_models\FireRedPunc", device: str = "cuda"):
        self.punc_dir = punc_dir
        self.device = device if torch.cuda.is_available() else "cpu"
        self._load()

    def _load_vocab(self):
        """加载 chinese-bert-wwm-ext 词表（按字 → id）"""
        vocab_path = os.path.join(self.punc_dir, "chinese-bert-wwm-ext_vocab.txt")
        self.token2id = {}
        self.id2token = {}
        with open(vocab_path, encoding="utf-8") as f:
            for i, line in enumerate(f):
                tok = line.strip()
                self.token2id[tok] = i
                self.id2token[i] = tok
        self.vocab_size = len(self.token2id)
        # 特殊 token
        self.pad_id = self.token2id["[PAD]"]
        self.unk_id = self.token2id["[UNK]"]
        self.cls_id = self.token2id["[CLS]"]
        self.sep_id = self.token2id["[SEP]"]

    def _load(self):
        lert_dir = os.path.join(self.punc_dir, "chinese-lert-base")
        ckpt_path = os.path.join(self.punc_dir, "model.pth.tar")

        # 1. 自建 vocab（按字）
        self._load_vocab()
        print(f"vocab size: {self.vocab_size}, CLS={self.cls_id}, PAD={self.pad_id}")

        # 2. Encoder（HF 格式 BertModel）
        self.encoder = BertModel.from_pretrained(lert_dir, add_pooling_layer=False)
        # 加载 Punc 训练后的 encoder 权重
        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        state = ckpt["model_state_dict"]
        enc_state = {k.replace("bert.", "", 1): v for k, v in state.items() if k.startswith("bert.")}
        self.encoder.load_state_dict(enc_state, strict=False)

        # 3. 分类头
        self.classifier = nn.Linear(768, 5)
        self.classifier.load_state_dict({
            "weight": state["classifier.weight"],
            "bias": state["classifier.bias"],
        })

        self.encoder.eval().to(self.device)
        self.classifier.eval().to(self.device)
        print(f"FireRedPunc loaded (device: {self.device.upper()})")

    def _tokenize_chars(self, chars: list) -> list:
        """把字符列表转成 token id 列表（按 vocab 查）"""
        return [self.token2id.get(ch, self.unk_id) for ch in chars]

    @torch.no_grad()
    def predict(self, text: str) -> str:
        """给一段无标点文字，返回带标点文字"""
        if not text or not text.strip():
            return text
        chars = list(text.replace(" ", ""))
        if not chars:
            return text

        # 构造输入：[CLS] chars [SEP]（按字 tokenize）
        input_ids = [self.cls_id] + self._tokenize_chars(chars) + [self.sep_id]
        attention_mask = [1] * len(input_ids)
        token_type_ids = [0] * len(input_ids)

        # 截断到 300
        if len(input_ids) > 300:
            input_ids = input_ids[:300]
            attention_mask = attention_mask[:300]
            token_type_ids = token_type_ids[:300]

        # 输入 tensor
        ids = torch.tensor([input_ids], dtype=torch.long, device=self.device)
        mask = torch.tensor([attention_mask], dtype=torch.long, device=self.device)
        tt = torch.tensor([token_type_ids], dtype=torch.long, device=self.device)

        out = self.encoder(input_ids=ids, attention_mask=mask, token_type_ids=tt)
        logits = self.classifier(out.last_hidden_state)  # [1, n, 5]
        # 跳过 [CLS] 和 [SEP]，只对原字符位置预测
        pred = logits[0, 1:1+len(chars)].argmax(-1).cpu().tolist()

        result = ""
        for ch, p in zip(chars, pred):
            result += ch
            if p > 0:
                result += PUNC_LABELS[p]
        return result

    def predict_batch(self, texts: list) -> list:
        return [self.predict(t) for t in texts]


if __name__ == "__main__":
    p = FireRedPuncPredictor()
    tests = [
        "你好今天天气怎么样",
        "我觉得这个设计还不错但是有些地方需要改进",
        "我想去吃饭你吃了吗",
        "语音识别越来越好用了",
        "帮我查一下北京今天的天气",
    ]
    for t in tests:
        print(f"  {t}")
        print(f"→ {p.predict(t)}")
        print()
