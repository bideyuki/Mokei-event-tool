"""
源暎フォントを各ページに埋め込む（単一HTML・オフライン動作のまま）

- ページごとに、出てくる文字だけを切り出して woff2 にし、HTML の FONTS:START〜END の間を書き換える
- 何度実行してもよい。文言を変えたら実行し直す
- 見出し・ロゴ＝源暎きわみゴ／本文＝源暎エムゴ v2（Regular・Heavy）。SIL OFL 1.1
- 利用者が入力した文字のうち、ページに無い字は端末の標準フォントで表示される
- 元フォント（.ttf）はリポジトリに入れない。場所は環境変数 GENEI_DIR、未指定なら Windows のユーザー用フォントフォルダ

準備（初回のみ）:  pip install fonttools brotli
実行:              python tools/embed_fonts.py
"""
import base64, glob, html, io, os, re, sys
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get("GENEI_DIR") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")
FONTS = [  # (元ファイル, font-family, font-weight)
    ("GenEiMGothic2-Regular.ttf", "GenEiMGo", "400"),
    ("GenEiMGothic2-Heavy.ttf", "GenEiMGo", "700 800"),
    ("GenEiKiwamiGo.ttf", "GenEiKiwami", "900"),
]
BASE = "".join(map(chr, range(0x20, 0x7F))) + "　、。・「」『』（）〜ー−¥％年月日火水木金土"


def jis_kanji():
    """JIS X 0208 の全文字（第1・第2水準の漢字、かな、記号）"""
    out = set()
    for row in range(0xA1, 0xF5):
        for cell in range(0xA1, 0xFF):
            try:
                out.add(bytes([row, cell]).decode("euc_jp"))
            except UnicodeDecodeError:
                pass
    return out


# 利用者の入力をその書体で見せるページは、ページに無い漢字も入れておく {(ページ, font-family): 追加する文字}
EXTRA = {("workcard.html", "GenEiKiwami"): jis_kanji()}  # 作品カードのイベント名
BLOCK = re.compile(r"(  /\* FONTS:START.*?\*/\n)(.*?)(  /\* FONTS:END \*/)", re.S)


def page_chars(s):
    s = re.sub(r"<style.*?</style>|<!--.*?-->", "", s, flags=re.S)
    # 埋め込みライブラリ（1行が極端に長い）は対象外
    s = "\n".join(l for l in s.split("\n") if len(l) < 20000)
    return {c for c in set(html.unescape(s)) | set(BASE) if c >= " "}


def make(path, chars):
    font = TTFont(path)
    missing = {c for c in chars if ord(c) not in font.getBestCmap()}
    o = subset.Options()
    o.flavor = "woff2"
    o.layout_features = ["kern", "palt", "vert"]
    sub = subset.Subsetter(o)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)
    font.flavor = "woff2"
    buf = io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode(), missing


def main():
    for f, _, _ in FONTS:
        if not os.path.exists(os.path.join(SRC, f)):
            sys.exit(f"元フォントが見つかりません: {os.path.join(SRC, f)}（環境変数 GENEI_DIR で場所を指定できます）")
    for path in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        s = open(path, encoding="utf-8", newline="").read()
        if not BLOCK.search(s.replace("\r\n", "\n")):
            print(f"対象外（FONTS の目印なし）: {os.path.basename(path)}")
            continue
        crlf = "\r\n" in s
        s = s.replace("\r\n", "\n")
        chars = page_chars(s)
        css = "  /* 源暎エムゴ v2・源暎きわみゴ（SIL OFL 1.1, Copyright (c) o_tamon ほか）から使う文字だけを切り出し */\n"
        lost = set()
        for f, fam, w in FONTS:
            data, missing = make(os.path.join(SRC, f), chars | EXTRA.get((os.path.basename(path), fam), set()))
            lost |= missing & chars
            css += f'  @font-face{{font-family:"{fam}";src:url("data:font/woff2;base64,{data}") format("woff2");font-weight:{w}}}\n'
        s = BLOCK.sub(lambda m: m.group(1) + css + m.group(3), s, count=1)
        if crlf:
            s = s.replace("\n", "\r\n")
        open(path, "w", encoding="utf-8", newline="").write(s)
        print(f"OK {os.path.basename(path)}  文字数 {len(chars)}  {len(s.encode()) // 1024}KB")
        rest = "".join(sorted(c for c in lost if ord(c) > 0x7F))
        if rest:
            print(f"   元フォントに無い文字（端末のフォントで表示）: {rest}")


if __name__ == "__main__":
    main()
