"""Sahne dosyası ve numaralı görsel klasörü için ortak yardımcılar (mcp_server ve stages kullanır)."""
import os
import re

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")
SCENE_SPLIT = re.compile(r"(?=\*\*SAHNE\s*\d+)")
_SCENE_NO = re.compile(r"\*\*SAHNE\s*(\d+)")
_EN_PROMPT = re.compile(r"\*\*İngilizce:\*\*\s*`([^`]+)`", re.S)
# Yeni biçim: satır başında "SCENE 1: ..." (ya da "SAHNE 1", "**SAHNE 1"); video promptu "Video Hareket Promptu (EN):" altında.
SCENE_HEAD = re.compile(r"(?im)^[ \t]*(?:\*\*)?[ \t]*(?:SAHNE|SCENE)[ \t]*(\d+)")
_VIDEO_EN_PROMPT = re.compile(
    r"(?:Video Hareket Promptu \(EN\)|Video Prompt):[ \t]*\n?(.+?)(?=\n[ \t]*-{3,}[ \t]*(?:\n|\Z)|\Z)", re.S | re.I)
# Replik satırı: '[0-4 s] @MANDY: ...'
_DIALOGUE = re.compile(r"(?m)^[ \t]*(\[[^\]\r\n]+\])[ \t]*([^\r\n:\[\]]{1,40}):[ \t]*(\S[^\r\n]*)$")
# Görsel dosyasındaki 'Dialogue:' başlığı ve altındaki replik satırları
_DIALOGUE_BLOCK = re.compile(r"(?im)^[ \t]*Dialogue:[^\n]*\n(?:[ \t]*\[[^\]\n]+\][^\n]*\n|[ \t]*\n)*")


def strip_dialogue(text: str) -> str:
    """Görsel üretimine replik gitmesin (karede yazı/altyazı çıkmasın)."""
    return _DIALOGUE_BLOCK.sub("", text)


def _with_dialogue(prompt: str, block: str) -> str:
    """Video promptunu tek satıra indirir ve bloktaki replikleri sonuna ekler."""
    says = []
    for time_, who, line in _DIALOGUE.findall(block):
        who = who.strip()
        if who.startswith("@"):
            who = who.lower()
        line = line.strip().strip('"“”').replace('"', "'")
        says.append(f'{time_} {who}: "{line}"')
    prompt = " ".join(_DIALOGUE.sub("", prompt).split())
    return f"{prompt} Dialogue: {' '.join(says)}" if says else prompt


def split_scenes(text: str) -> list[str]:
    """Metni sahne bloklarına böler (satır başındaki '**SAHNE N' ve 'SCENE N:' başlıklarını tanır)."""
    heads = list(SCENE_HEAD.finditer(text))
    return [
        text[m.start(): heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()
        for i, m in enumerate(heads)
    ]


def count_scenes(text: str) -> int:
    """Sahne sayısı; başlık bulunamazsa eski kalıplara, o da yoksa 1'e düşer."""
    return (
        len(split_scenes(text))
        or len(re.findall(r"\*\*SAHNE\s*\d+", text))
        or len(re.findall(r"SAHNE\s*\d+", text, re.I))
        or 1
    )


def scan_images(folder: str) -> dict[int, str]:
    """Klasördeki N.jpg / N.png / N.webp dosyaları -> {sahne_no: tam_yol}."""
    images = {}
    for fn in os.listdir(folder):
        stem, ext = os.path.splitext(fn)
        if ext.lower() in IMG_EXTS and stem.strip().isdigit():
            images[int(stem)] = os.path.join(folder, fn)
    return images


def parse_prompts(text: str) -> dict[int, str]:
    """videolar.txt metni -> {sahne_no: İngilizce prompt}.

    Eski biçim: ters tırnak içindeki '**İngilizce:**' metni. Yeni biçim: 'SCENE N:' bloğundaki 'Video Prompt:'
    (ya da 'Video Hareket Promptu (EN):') + 'Dialogue:' replikleri.
    """
    prompts = {}
    for part in SCENE_SPLIT.split(text):
        m = _SCENE_NO.match(part)
        if not m:
            continue
        en = _EN_PROMPT.search(part)
        if en:
            prompts[int(m.group(1))] = en.group(1).strip()
    if prompts:
        return prompts
    for block in split_scenes(text):
        m = SCENE_HEAD.match(block)
        en = _VIDEO_EN_PROMPT.search(block)
        if m and en and en.group(1).strip():
            prompts[int(m.group(1))] = _with_dialogue(en.group(1), block)
    return prompts
