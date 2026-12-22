"""
Normalizer: Surface language normalization for Personal Cognitive Agent (PCA).

Cleans conversational noise, discourse particles, colloquial Indonesian affixes,
and common abbreviations while preserving semantic intent, punctuation boundaries,
and code-switching context.
"""

import re
from typing import List, Tuple


class TextNormalizer:
    """Normalizes natural conversational text across English, Indonesian, and mixed dialects."""

    # Discourse particles and polite address prefixes in casual Indonesian
    SALUTATIONS = {
        "bang", "mas", "kak", "pak", "bu", "bro", "sis", "min", "gan", "om", "bray", "coy", "eh"
    }

    ACTION_PARTICLES = {
        "gas", "gaskeun", "kuy", "ayok", "ayo", "coba", "tolong", "please", "pls", "plz", "mohon", "silakan", "bisa", "langsung"
    }

    DISCOURSE_CLITICS = {
        "dong", "nih", "tuh", "deh", "lah", "kan", "sih", "kok", "ya", "yah"
    }

    # Common short forms and abbreviations (Indonesian & English)
    ABBREVIATIONS = {
        "yg": "yang",
        "dgn": "dengan",
        "utk": "untuk",
        "sdh": "sudah",
        "uda": "sudah",
        "udah": "sudah",
        "blm": "belum",
        "td": "tadi",
        "tdi": "tadi",
        "kmrn": "kemaren",
        "kemaren": "kemarin",
        "bgt": "banget",
        "aja": "saja",
        "gue": "saya",
        "gw": "saya",
        "gua": "saya",
        "lu": "kamu",
        "lo": "kamu",
        "elu": "kamu",
        "g": "tidak",
        "ga": "tidak",
        "gak": "tidak",
        "nggak": "tidak",
        "sy": "saya",
        "km": "kamu",
        "dpt": "dapat",
        "bbrp": "beberapa",
        "pls": "please",
        "plz": "please",
        "jlnkan": "jalankan",
        "jln": "jalan",
        "trs": "terus",
        "doc": "dokumen",
    }

    # Bounded domain typo corrections (Never arbitrary executable fuzzy-matching)
    TYPO_MAP = {
        "githb": "github",
        "gihub": "github",
        "git-hub": "github",
        "vscdoe": "vscode",
        "vsocde": "vscode",
        "broswer": "browser",
        "borwser": "browser",
        "googl": "google",
        "gogole": "google",
        "goolge": "google",
        "reasearch": "research",
        "reserch": "research",
        "dawnload": "download",
        "downloadn": "download",
        "donlod": "download",
        "pyton": "python",
        "pyhton": "python",
        "notpad": "notepad",
        "notepd": "notepad",
        "calclator": "calculator",
        "kalkulator": "calculator",
    }

    # Common Indonesian colloquial verb root stems
    COLLOQUIAL_VERB_MAP = {
        "bukain": "buka",
        "bukakan": "buka",
        "cariin": "cari",
        "carikan": "cari",
        "nyari": "cari",
        "nyariin": "cari",
        "jalanin": "jalankan",
        "jalankan": "jalankan",
        "downloadin": "download",
        "masukin": "masukkan",
        "taruh": "taruh",
        "simpanin": "simpan",
        "ambilin": "ambil",
        "lihatin": "lihat",
        "liatin": "lihat",
        "liat": "lihat",
        "ngeliat": "lihat",
        "bacain": "baca",
        "hapusin": "hapus",
        "bikin": "buat",
        "bikinin": "buat",
        "pindahin": "pindah",
        "luncurkan": "buka",
        "luncurin": "buka",
        "salin": "salin",
    }

    def normalize(self, text: str) -> str:
        """
        Produces normalized text preserving key verbs, entities, targets, and punctuation.
        """
        raw = text.strip()
        if not raw:
            return ""

        tokens = raw.split()
        normalized_tokens: List[str] = []

        for token in tokens:
            lower_token = token.lower().strip(".,?!:;\"'()")

            # 1. Check Typo map
            if lower_token in self.TYPO_MAP:
                token_clean = self.TYPO_MAP[lower_token]
            # 2. Check Colloquial verb transformations
            elif lower_token in self.COLLOQUIAL_VERB_MAP:
                token_clean = self.COLLOQUIAL_VERB_MAP[lower_token]
            # 3. Check Abbreviations
            elif lower_token in self.ABBREVIATIONS:
                token_clean = self.ABBREVIATIONS[lower_token]
            # 4. Check Indonesian verbal suffix -in or -kan if length > 4
            elif lower_token.endswith("in") and len(lower_token) > 4:
                stem = lower_token[:-2]
                if stem in ("buka", "cari", "jalan", "simpan", "ambil", "lihat", "hapus", "buat", "tulis"):
                    token_clean = stem
                else:
                    token_clean = lower_token
            elif lower_token.endswith("kan") and len(lower_token) > 5:
                stem = lower_token[:-3]
                if stem in ("buka", "cari", "jalan", "simpan", "ambil", "lihat", "hapus", "buat", "tulis"):
                    token_clean = stem
                else:
                    token_clean = lower_token
            else:
                token_clean = lower_token

            normalized_tokens.append(token_clean)

        return " ".join(normalized_tokens)

    def detect_language_and_style(self, text: str) -> Tuple[str, str]:
        """
        Infers language ('id', 'en', 'mixed') and style ('formal', 'casual', 'slang').
        """
        lower = text.lower()
        tokens = set(re.findall(r"[a-z0-9_\-]+", lower))

        slang_markers = {"gas", "gaskeun", "kuy", "bgt", "gw", "gue", "lu", "dong", "nih", "tuh", "deh"}
        casual_markers = set(self.SALUTATIONS) | set(self.DISCOURSE_CLITICS) | set(self.COLLOQUIAL_VERB_MAP.keys())
        formal_id_markers = {"tolong", "mohon", "silakan", "aplikasi", "berkas", "direktori", "laporan", "penelitian"}
        formal_en_markers = {"please", "would", "could", "kindly", "application", "directory", "report"}

        is_slang = bool(tokens & slang_markers)
        is_casual = bool(tokens & casual_markers)

        # Style classification
        if is_slang:
            style = "slang"
        elif is_casual:
            style = "casual"
        elif any(w in lower for w in formal_en_markers) or any(w in lower for w in formal_id_markers):
            style = "formal"
        else:
            style = "casual" if len(tokens) <= 3 else "formal"

        # Distinct lexical indicators (shared computing terms like 'folder', 'browser' excluded from biased counts)
        id_distinct = {
            "buka", "bukain", "cari", "cariin", "jalan", "jalanin", "taruh", "masuk", "simpan",
            "hapus", "buat", "bikin", "yang", "terus", "lalu", "di", "ke", "ini",
            "itu", "kemarin", "tadi", "biasa", "gue", "gw", "lu", "bang", "gas", "tolong",
            "proyek", "riset", "penelitian", "dong", "nih", "deh", "saja", "tidak", "saya",
            "kamu", "dengan", "untuk", "sudah", "belum", "kuy", "gaskeun", "nggak"
        }
        en_distinct = {
            "open", "search", "find", "read", "run", "delete", "create",
            "the", "and", "then", "my", "your", "yesterday", "usual", "paper",
            "please", "would", "could", "kindly", "into", "from", "with"
        }

        id_count = len(tokens & id_distinct)
        en_count = len(tokens & en_distinct)

        if id_count > 0 and en_count > 0:
            lang = "mixed"
        elif id_count > 0:
            lang = "id"
        elif en_count > 0:
            lang = "en"
        else:
            lang = "en"

        return lang, style

    def strip_discourse_and_salutations(self, text: str) -> str:
        """
        Removes leading salutations (e.g. 'bang', 'tolong') and trailing clitics ('dong', 'nih').
        """
        tokens = text.split()
        if not tokens:
            return ""

        # Strip leading salutations / conversational starters
        start_idx = 0
        while start_idx < len(tokens):
            w = tokens[start_idx].lower().strip(".,?!")
            if w in self.SALUTATIONS or w in self.ACTION_PARTICLES:
                start_idx += 1
            elif start_idx > 0 and (w in ("aja", "saja") or w in self.DISCOURSE_CLITICS):
                start_idx += 1
            else:
                break

        tokens = tokens[start_idx:]
        if not tokens:
            return ""

        # Strip trailing discourse particles
        end_idx = len(tokens)
        while end_idx > 1:
            w = tokens[end_idx - 1].lower().strip(".,?!")
            if w in self.DISCOURSE_CLITICS or w in ("dong", "nih", "deh", "tuh", "aja", "saja", "gak", "nggak"):
                end_idx -= 1
            else:
                break

        return " ".join(tokens[:end_idx])
