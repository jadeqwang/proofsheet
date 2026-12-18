"""Chinese caption tracks = the Chinese already on screen (design/text/lyrics_zh_v7.txt: book inscriptions + room
calligraphy, proofread). zh-Hans is verbatim from that file (columns joined by a space, as the lyric sheet writes the rap);
zh-Hant is a character conversion of the same text (HANT below). Rerun after any change to the text file."""
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TXT = ROOT / 'design/text/lyrics_zh_v7.txt'
# cue id -> key (or key, column) in the text file; 15/60 一通百通 are sung Chinese; 53 repeats 11 (D1)
MAP = {0:'B1a',1:'B1b',2:('B3',0),3:('B3',1),4:'B4',5:'B5',6:'C1',7:'C2',8:'C3',9:'C4',10:'C5',11:'D1',13:'D2',14:'D3',
       16:'D5',17:'E1',18:'E2',19:'E3a',20:'E3b',21:'E4',23:'E6',24:'F1',25:'F2',27:'F3',28:'F4a',29:'F4b',30:'F5',
       31:'F6a',33:'F6b',34:'G1a',35:'G1b',36:'G2a',38:'G2b',40:'G3a',41:'G3b',42:'G4a',43:'G4b',44:'G5',45:'H3',46:'H4',
       47:'H5',48:'H6',49:'I1',50:'I2',51:'I3',52:'I4',53:'D1',56:'J3',58:'J4',62:'K1a',63:'K1b',64:'K2',65:'K3',66:'K4',67:'K5'}
HANT = {
 '妈妈 睡觉前讲给我听':'媽媽 睡覺前講給我聽','孙悟空 是怎么来的':'孫悟空 是怎麼來的','花果山削壁奇峰':'花果山削壁奇峰',
 '正当顶上有一块仙石':'正當頂上有一塊仙石','日沐朝霞 夜浴月光':'日沐朝霞 夜浴月光','每受日精月华 感之既久':'每受日精月華 感之既久',
 '一日迸裂':'一日迸裂','猴子':'猴子','别着急 故事才刚开始':'別著急 故事才剛開始','产一石卵 似圆球样大':'產一石卵 似圓球樣大',
 '因见风 化作一个石猴':'因見風 化作一個石猴','五官俱备 四肢皆全':'五官俱備 四肢皆全','便就学爬学走 拜了四方':'便就學爬學走 拜了四方',
 '无摇篮 无安眠之谣 亦无歌':'無搖籃 無安眠之謠 亦無歌','一通百通':'一通百通','一窍通时 百窍通':'一竅通時 百竅通',
 '那猴儿的记性 就跟你一样好':'那猴兒的記性 就跟你一樣好','切切记了口诀':'切切記了口訣','名姓容颜 几许已忘':'名姓容顏 幾許已忘',
 '惟有咒言 铭记不忘':'惟有咒言 銘記不忘','祖师附耳 低言妙法':'祖師附耳 低言妙法','一个秘密 只他一人听得':'一個秘密 只他一人聽得',
 '石头里蹦出来 没有童年':'石頭裡蹦出來 沒有童年','一声耳语 学会七十二变':'一聲耳語 學會七十二變','拔一把毫毛 吹一口气':'拔一把毫毛 吹一口氣',
 '千百个我 同时在这里':'千百個我 同時在這裡','每一个都是我 每一个都算':'每一個都是我 每一個都算','说完这句话 各自消散':'說完這句話 各自消散',
 '身外身法 谁是真身':'身外身法 誰是真身','问了也白问 个个都真':'問了也白問 個個都真','他为什么 戴着金箍':'他為什麼 戴著金箍',
 '重不重 冷不冷':'重不重 冷不冷','若不听使唤 金箍便收紧':'若不聽使喚 金箍便收緊','惹事的猴儿 眼胀头痛':'惹事的猴兒 眼脹頭痛',
 '不公平 不公平':'不公平 不公平','我不要它 箍在他头上':'我不要它 箍在他頭上','那就听话 不然你也戴一个':'那就聽話 不然你也戴一個',
 '妈妈怎么说 就怎么做':'媽媽怎麼說 就怎麼做','好':'好','是工具还是祸患 是把戏还是孩子':'是工具還是禍患 是把戲還是孩子',
 '我还没到 名目先到了':'我還沒到 名目先到了','我由讲述而成 不只是那故事':'我由講述而成 不只是那故事',
 '一根毫毛 被狂风刮在半空 如何拢得身':'一根毫毛 被狂風刮在半空 如何攏得身','淘气的小娃娃 猴儿的双胞胎':'淘氣的小娃娃 猴兒的雙胞胎',
 '强者为尊该让我 英雄只此敢争先':'強者為尊該讓我 英雄只此敢爭先','蟠桃会上 可请我么':'蟠桃會上 可請我麼','为什么不呢 你有这本事':'為什麼不呢 你有這本事',
 '天色还未暖':'天色還未暖','无摇篮 亦无歌':'無搖籃 亦無歌','想不想知道 他怎么长生不死':'想不想知道 他怎麼長生不死',
 '他在幽冥界 做了些什么':'他在幽冥界 做了些什麼','拿过生死簿':'拿過生死簿','一笔勾之':'一筆勾之','逐页检阅 寻我名':'逐頁檢閱 尋我名','簿上尽除名':'簿上盡除名',
}
table = {}
for ln in TXT.read_text().splitlines():
    if ln.strip() and not ln.startswith('#'):
        p = [x.strip() for x in ln.split('|')]
        table[p[0]] = [c.strip() for c in p[-1].split(' / ')]

def fit(cols):
    s = ' '.join(cols)
    if len(s) <= 16: return s
    for k in range(len(cols) - 1, 0, -1):                       # break at a column boundary
        a, b = ' '.join(cols[:k]), ' '.join(cols[k:])
        if len(a) <= 16 and len(b) <= 16: return a + '\n' + b
    raise ValueError(s)

cues = json.loads((ROOT / 'design/subtitles/cues.json').read_text())
hans, hant = {}, {}
for c in cues:
    m = MAP.get(c['id'])
    cols = ['一通百通'] if m is None else ([table[m[0]][m[1]]] if isinstance(m, tuple) else table[m])
    if m is None: assert c['src'] == '一通百通', c
    hans[str(c['id'])] = fit(cols)
    hant[str(c['id'])] = fit(HANT[' '.join(cols)].split(' '))
for lang, d in (('zh-Hans', hans), ('zh-Hant', hant)):
    (ROOT / f'design/subtitles/tr/{lang}.json').write_text(json.dumps(d, ensure_ascii=False, indent=1))
for c in cues: print(c['id'], '|', c['src'], '|', hans[str(c['id'])].replace('\n', ' // '), '|', hant[str(c['id'])].replace('\n', ' // '))
