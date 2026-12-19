# 競技唐詩花牌｜卡牌美術與生成規格書（Card Design Specification）

> **文件版本**：v1.0（滿版薄霧水墨定案版）  
> **適用專案**：競技唐詩花牌（唐詩絕句大比拼）  
> **設計目標**：完整融合日本競技花牌（競技かるた）標準取札視覺規範與《唐詩三百首》絕句意境，透過統一風格的 AI 圖像生成達成「一詩一畫」，並兼顧高壓手速搶牌時的極致文字辨識度。

---

## 一、核心視覺定位與設計原則

1. **一詩一畫（Poem-Specific Sumi-e）**：24 首唐詩絕句各自擁有專屬水墨意境畫面，將詩中的關鍵景物（月、竹、古琴、孤舟、寒山寺、楓林、玉門關等）轉譯為淡雅水墨底圖。
2. **競技優先、零干擾搶牌（Legibility First）**：
   - 背景水墨嚴格鎖定在 **15%～22% 低對比度薄霧濃淡**，確保濃墨黑字與底圖之間維持極高明度反差。
   - 中央垂直文字區維持明亮、柔和、無雜亂筆觸的宣紙留白／極淡煙嵐，不遮擋、不干擾玩家在 1 秒內快速掃描辨讀。
3. **跨牌組高度統一性（Style Consistency）**：
   - 全部 24 張牌採用同一組外框色碼、同一組宣紙色溫、同一套純單色水墨技法與同一套繁體毛筆楷書風格，確保整副牌如同一位畫師繪製的典藏套組。
4. **牌背決議**：本次規格專注於 **24 張正面取札（`p01`～`p24`）**，不額外生成牌背圖片（翻面時沿用程式繪製之深松綠和紙牌背）。

---

## 二、物理比例、邊框與色彩規格

| 項目 | 規格數值與說明 |
| :--- | :--- |
| **標準長寬比** | 真實競技取札比例 `52 : 73`（AI 生圖標準比例設為 **`3 : 4`** 滿版輸出，無外部桌面背景與留白邊） |
| **外框設計** | 單層俐落霧面深松綠紙邊（**`#1d4d32`**），厚度均勻（約佔牌寬 `4.5%～5.5%`），不加花俏金邊或複雜內框 |
| **紙面底材** | 暖米白手工宣紙質感（約 `#faf6ec`～`#f5efe0`），帶有極細微自然紙張纖維，避免刺眼純白 `#ffffff` |
| **水墨色調** | **純單色淡雅水墨**（柔和灰黑淡墨，無高彩度亮色塊），整體視覺濃度控制在 `15%～22%` 薄霧感 |
| **畫面構圖** | **滿版薄霧鋪底（Full-Bleed）**：遠山、雲霧、江水、枝葉自然鋪展於全牌面；較具象的主體細節（船、亭、窗格、古琴、石階等）柔和配置於上下方與四角邊緣，中央留出清爽煙嵐供文字浮現 |
| **禁止元素** | ❌ 嚴禁出現桌面／榻榻米背景、❌ 嚴禁出現簡體字或錯字、❌ 嚴禁額外出現朱紅落款印章／浮水印／作者簽名（避免干擾視覺與搶牌） |

---

## 三、文字內容與直排書法排版規格

- **顯示內容**：每張取札僅顯示該首絕句的 **「後兩句（下聯）」**（前兩句由 TTS 語音朗讀）。
- **書寫方向**：傳統中文直式書寫、**由上至下、由右至左**共兩直欄：
  - **右欄**：後兩句之第一句（對應 `poems.json` 之 `lowerLines[0]`）
  - **左欄**：後兩句之第二句（對應 `poems.json` 之 `lowerLines[1]`）
- **字體風格**：溫潤飽滿、筆畫清晰端正的 **繁體中文毛筆楷書**（視覺參考 **`LXGW WenKai TC Bold` 霞鶩文楷粗體** 或標準楷體），墨色為深沉濃墨黑（約 `#12110e`）。
- **五言／七言對齊原則**：
  - 五言絕句（每欄 5 字）：字級較大、行間與上下留白舒展。
  - 七言絕句（每欄 7 字）：字級略微收斂，確保首尾兩字與上下綠框保持乾淨呼吸距離，不貼邊、不裁切。

---

## 四、遊戲程式整合規格與檔案命名

### 1. 素材存放與命名規範
所有正式生成的 24 張成品牌圖片皆統一存放於專案根目錄之 `assets/` 資料夾，檔名嚴格對應 `poems.json` 的 `id` 欄位：
```text
assets/
├── p01.jpg   # 竹里館
├── p02.jpg   # 九月九日憶山東兄弟
├── ...
└── p24.jpg   # 出塞
```
*(支援 `.jpg` 或 `.png`，建議解析度至少 `768 × 1024` 以上，以確保右側放大鏡依然極度銳利。)*

### 2. 遊戲內雙尺寸呈現規劃（供後續「開始動工」階段串接）
- **場上對戰歌牌**：程式讀取 `assets/{id}.jpg` 後，以高精度平滑縮放（`pygame.transform.smoothscale`）輸出至 `104 × 144 px` 並存入 `card_front_cache` 記憶體快取，維持 60fps 零卡頓。
- **右側「背牌即時放大鏡」**：直接從原圖縮放至 `206 × 286 px`（約 2 倍大），讓玩家在背牌階段滑鼠懸停時能完整欣賞細膩水墨意境與清晰書法。
- **備援機制（Fallback）**：若 `assets/{id}.jpg` 尚未放入資料夾，程式自動退回原有的純程式繪製牌面，確保專案在任何階段皆不會因缺圖當機。

---

## 五、統一風格 Prompt 工程模板（Style Consistency Protocol）

為避免批次生成 24 張時產生「風格飄移（Style Drift）」，所有 Prompt 皆鎖定**完全相同的結構公式**：

```text
[1. 滿版比例與去背景鎖定]
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin).

[2. 外框與宣紙底材鎖定]
Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper.

[3. 薄霧單色水墨技法與對比度鎖定]
Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): {該首詩專屬水墨意象描述}.

[4. 繁體直排書法鎖定]
Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "{右欄文字}", left column "{左欄文字}".
```

### 風格錨定操作建議
1. **第 1 張定錨**：先生成 1 張最滿意的成品牌（建議從筆畫較簡潔的 `p14`《靜夜思》或 `p01`《竹里館》開始）。
2. **第 2～24 張參考生成**：若使用的生圖模型支援上傳參考圖（Style Reference），將定錨成品一併附上並註明「維持相同深松綠外框、宣紙色溫、薄霧水墨濃淡與楷書字體，僅替換畫面意象與文字」。
3. **繁體字品管**：若遇到筆畫較繁的漢字（如 `簑`、`擷`、`鶯`、`蠟`、`燭`、`懸`）產生筆畫黏連或變成簡體字，請直接重抽該張直到 100% 正確。

---

## 六、24 首唐詩絕句「一詩一畫」完整規格與 Prompt 總表

### `p01.jpg`｜《竹里館》唐・王維（五言絕句）
- **牌面直書**：右欄 `深林人不知` ／ 左欄 `明月來相照`（下句首字：**深**）
- **水墨意象**：左右邊緣薄霧翠竹拔地而起、上方柔和圓月光暈、右下極簡古琴靜臥。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): slender misty bamboo stalks along left and right edges, soft pale full moon halo near top, minimalist guqin zither near lower right. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "深林人不知", left column "明月來相照".
```

### `p02.jpg`｜《九月九日憶山東兄弟》唐・王維（七言絕句）
- **牌面直書**：右欄 `遙知兄弟登高處` ／ 左欄 `遍插茱萸少一人`（下句首字：**遙**）
- **水墨意象**：上方薄霧秋山遠峰與細小登高剪影、中段流雲、下方邊角茱萸細枝。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): misty autumn mountain peaks near upper half with tiny silhouettes climbing a ridge, airy clouds across center, delicate dogwood twigs (茱萸) near lower corners. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "遙知兄弟登高處", left column "遍插茱萸少一人".
```

### `p03.jpg`｜《滁州西澗》唐・韋應物（七言絕句）
- **牌面直書**：右欄 `春潮帶雨晚來急` ／ 左欄 `野渡無人舟自橫`（下句首字：**春**）
- **水墨意象**：左上垂柳深樹與停枝小黃鸝、中段斜風細雨薄霧、下方無人渡口橫斜孤舟。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): overhanging leafy willow branches with a tiny songbird near upper left, delicate diagonal spring rain mist across center, empty wooden ferry boat drifting obliquely on quiet water ripples below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "春潮帶雨晚來急", left column "野渡無人舟自橫".
```

### `p04.jpg`｜《江雪》唐・柳宗元（五言絕句）
- **牌面直書**：右欄 `孤舟簑笠翁` ／ 左欄 `獨釣寒江雪`（下句首字：**孤**）
- **水墨意象**：上方積雪寒山隱於冬霧、中段空濛江面、右下孤舟與披簑戴笠垂釣老翁。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): snow-covered distant winter mountains fading in upper mist, tranquil misty winter river across center, lone small covered boat with a straw-cloak-and-hat fisherman angling near lower right. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "孤舟簑笠翁", left column "獨釣寒江雪".
```

### `p05.jpg`｜《江南春》唐・杜牧（七言絕句）
- **牌面直書**：右欄 `南朝四百八十寺` ／ 左欄 `多少樓臺煙雨中`（下句首字：**南**）
- **水墨意象**：上方春雨煙嵐中隱現層疊南朝古寺塔影、下方垂柳細枝與水村樓閣輪廓。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): layered Southern Dynasties temple pagodas and pavilions emerging from drifting spring rain mist across upper hills, soft willow tendrils and quiet Jiangnan water village below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "南朝四百八十寺", left column "多少樓臺煙雨中".
```

### `p06.jpg`｜《黃鶴樓送孟浩然之廣陵》唐・李白（七言絕句）
- **牌面直書**：右欄 `孤帆遠影碧空盡` ／ 左欄 `唯見長江天際流`（下句首字：**孤**）
- **水墨意象**：左上春柳與黃鶴樓飛檐隱約可見、中段遼闊長江煙波天際、右下遠去孤帆。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): spring willow branches and faint riverside pavilion eaves near upper left, vast airy misty Yangtze river horizon across center, tiny lone sailboat disappearing into distant river mist near lower right. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "孤帆遠影碧空盡", left column "唯見長江天際流".
```

### `p07.jpg`｜《宮詞》唐・張祜（五言絕句）
- **牌面直書**：右欄 `一聲何滿子` ／ 左欄 `雙淚落君前`（下句首字：**一**）
- **水墨意象**：上方深宮飛檐與薄雲、中段靜謐留白、下方雕欄玉砌與垂柳絲縷。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): quiet ancient Tang palace upturned roof eaves and drifting clouds in upper mist, airy open center, carved palace stone balustrade with slender weeping willow strands along the bottom. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "一聲何滿子", left column "雙淚落君前".
```

### `p08.jpg`｜《楓橋夜泊》唐・張繼（七言絕句）
- **牌面直書**：右欄 `姑蘇城外寒山寺` ／ 左欄 `夜半鐘聲到客船`（下句首字：**姑**）
- **水墨意象**：左上寒山古寺塔影與江楓、中段夜江薄霧、下方石拱橋與靜泊小客船。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): misty distant hillside Hanshan temple pagoda and autumn maple leaves in upper left, hazy night river mist across center, arched stone bridge and small moored wooden passenger boat on gentle ripples below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "姑蘇城外寒山寺", left column "夜半鐘聲到客船".
```

### `p09.jpg`｜《塞下曲》唐・盧綸（五言絕句）
- **牌面直書**：右欄 `欲將輕騎逐` ／ 左欄 `大雪滿弓刀`（下句首字：**欲**）
- **水墨意象**：上方雪夜雲層與高飛孤雁剪影、中段漫天飛雪薄霧、下方覆雪古弓與戰刀。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): high-flying wild geese silhouettes gliding across snowy night clouds near top, airy falling snow haze across center, ancient recurve bow and sabre lightly dusted with snow near the lower edge. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "欲將輕騎逐", left column "大雪滿弓刀".
```

### `p10.jpg`｜《春曉》唐・孟浩然（五言絕句）
- **牌面直書**：右欄 `夜來風雨聲` ／ 左欄 `花落知多少`（下句首字：**夜**）
- **水墨意象**：上方春花枝頭與啼鳥、中段晨霧、下方雨後庭院飄落花瓣。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): delicate spring blossom branches with two tiny singing songbirds near upper corners, soft morning mist across center, fragile fallen petals scattered gently across damp courtyard ground below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "夜來風雨聲", left column "花落知多少".
```

### `p11.jpg`｜《寒食》唐・韓翃（七言絕句）
- **牌面直書**：右欄 `日暮漢宮傳蠟燭` ／ 左欄 `輕煙散入五侯家`（下句首字：**日**）
- **水墨意象**：上方東風御柳斜枝與飛花、中段薄暮淡霧、下方漢宮飛檐與裊裊燭煙。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): wind-swaying spring willow branches and drifting flower petals across top, airy pale dusk mist across center, faint Tang palace roofs with delicate wisps of candle smoke rising softly below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "日暮漢宮傳蠟燭", left column "輕煙散入五侯家".
```

### `p12.jpg`｜《涼州詞》唐・王之渙（七言絕句）
- **牌面直書**：右欄 `羌笛何須怨楊柳` ／ 左欄 `春風不度玉門關`（下句首字：**羌**）
- **水墨意象**：上方萬仞高山白雲與黃河遠流、中段塞外薄煙、下方玉門關孤城與羌笛楊柳枝。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): towering misty frontier mountains and winding Yellow River fading into white clouds above, airy desert haze across center, solitary stone frontier pass (Yumen Pass) with a slender bamboo flute and single willow twig below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "羌笛何須怨楊柳", left column "春風不度玉門關".
```

### `p13.jpg`｜《江畔獨步尋花》唐・杜甫（七言絕句）
- **牌面直書**：右欄 `留連戲蝶時時舞` ／ 左欄 `自在嬌鶯恰恰啼`（下句首字：**留**）
- **水墨意象**：上下邊角繁花壓枝、輕盈戲蝶與嬌鶯停枝、中段春日薄霧。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): abundant delicate spring flower branches hanging lightly along top and bottom borders, airy spring garden mist across center, tiny fluttering butterflies and a perched oriole bird softly sketched near corners. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "留連戲蝶時時舞", left column "自在嬌鶯恰恰啼".
```

### `p14.jpg`｜《靜夜思》唐・李白（五言絕句）
- **牌面直書**：右欄 `舉頭望明月` ／ 左欄 `低頭思故鄉`（下句首字：**舉**）
- **水墨意象**：左上明月與清雲、中段靜謐月光薄霧、下方古樸木格窗與庭院屋檐。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): soft pale full moon and drifting night clouds near upper left, serene moonlight mist across center, delicate traditional wooden lattice window and tranquil courtyard eaves along the bottom. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "舉頭望明月", left column "低頭思故鄉".
```

### `p15.jpg`｜《登鸛雀樓》唐・王之渙（五言絕句）
- **牌面直書**：右欄 `欲窮千里目` ／ 左欄 `更上一層樓`（下句首字：**欲**）
- **水墨意象**：左上落日依山、中段黃河蜿蜒山谷煙嵐、右下高聳鸛雀樓木閣。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): pale setting sun sinking behind misty layered mountains near upper left, broad winding Yellow River flowing through airy valley mist across center, elegant multi-story wooden pavilion (Stork Tower) near lower right. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "欲窮千里目", left column "更上一層樓".
```

### `p16.jpg`｜《早發白帝城》唐・李白（七言絕句）
- **牌面直書**：右欄 `兩岸猿聲啼不住` ／ 左欄 `輕舟已過萬重山`（下句首字：**兩**）
- **水墨意象**：左右兩岸重疊三峽陡峰與晨雲、中段江霧、下方疾駛輕舟。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): towering misty Three Gorges mountain cliffs flanking left and right edges with soft morning clouds near top, airy river mist across center, tiny swift wooden skiff gliding rapidly through gorge waters below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "兩岸猿聲啼不住", left column "輕舟已過萬重山".
```

### `p17.jpg`｜《鹿柴》唐・王維（五言絕句）
- **牌面直書**：右欄 `返景入深林` ／ 左欄 `復照青苔上`（下句首字：**返**）
- **水墨意象**：外緣幽深松林、中段斜射夕陽餘暉光束穿透林霧、下方苔石林地。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): quiet deep mountain forest pines along outer edges, soft diagonal beams of late afternoon sun filtering through airy mist across center, serene moss-covered stones and forest floor below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "返景入深林", left column "復照青苔上".
```

### `p18.jpg`｜《相思》唐・王維（五言絕句）
- **牌面直書**：右欄 `願君多採擷` ／ 左欄 `此物最相思`（下句首字：**願**）
- **水墨意象**：左上與右下輕盈舒展的南國紅豆枝椏與圓潤豆果、中段淡雅春霧。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): graceful slender southern red-bean branches with delicate leaves and small clustered bean pods arching softly from upper-left and lower-right edges, airy pale spring mist filling the center. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "願君多採擷", left column "此物最相思".
```

### `p19.jpg`｜《山行》唐・杜牧（七言絕句）
- **牌面直書**：右欄 `停車坐愛楓林晚` ／ 左欄 `霜葉紅於二月花`（下句首字：**停**）
- **水墨意象**：左上細緻楓葉垂枝、中段白雲遠山煙嵐、右下蜿蜒山間石徑。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): delicate autumn maple branches dipping across upper left, soft cloud-veiled mountain slopes across center, gentle winding stone path ascending from lower right. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "停車坐愛楓林晚", left column "霜葉紅於二月花".
```

### `p20.jpg`｜《送元二使安西》唐・王維（七言絕句）
- **牌面直書**：右欄 `勸君更盡一杯酒` ／ 左欄 `西出陽關無故人`（下句首字：**勸**）
- **水墨意象**：上方晨雨清新柳枝、中段送別古道薄霧、下方客舍屋檐與餞別小酒杯。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): fresh weeping willow branches in delicate morning rain mist along upper edges, airy hazy farewell road across center, quiet riverside tavern eaves and a small classical wine cup near lower edge. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "勸君更盡一杯酒", left column "西出陽關無故人".
```

### `p21.jpg`｜《涼州詞》唐・王翰（七言絕句）
- **牌面直書**：右欄 `醉臥沙場君莫笑` ／ 左欄 `古來征戰幾人回`（下句首字：**醉**）
- **水墨意象**：遠景塞外軍帳與沙丘薄霧、下方葡萄枝藤、夜光杯與古典琵琶。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): distant frontier military camp tents and desert dunes in soft horizon mist, airy open center, delicate grape vine, antique wine goblet (夜光杯), and classical pipa lute along the lower edge. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "醉臥沙場君莫笑", left column "古來征戰幾人回".
```

### `p22.jpg`｜《尋隱者不遇》唐・賈島（五言絕句）
- **牌面直書**：右欄 `只在此山中` ／ 左欄 `雲深不知處`（下句首字：**只**）
- **水墨意象**：左上蒼勁古松枝椏、中段雲海繚繞深山群峰、下方隱入雲霧的山道。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): gnarled ancient pine tree branches reaching softly from upper left, thick dreamy drifting white clouds veiling tall mountain peaks across center, winding hidden mountain trail below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "只在此山中", left column "雲深不知處".
```

### `p23.jpg`｜《芙蓉樓送辛漸》唐・王昌齡（七言絕句）
- **牌面直書**：右欄 `洛陽親友如相問` ／ 左欄 `一片冰心在玉壺`（下句首字：**洛**）
- **水墨意象**：上方斜織寒雨與楚山孤影、中段江霧、下方芙蓉樓飛檐與澄澈玉壺。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): diagonal chilly night rain mist over solitary distant Chu mountains above, airy misty river expanse across center, tranquil riverside pavilion eaves and an elegant translucent jade vessel (玉壺) motif below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "洛陽親友如相問", left column "一片冰心在玉壺".
```

### `p24.jpg`｜《出塞》唐・王昌齡（七言絕句）
- **牌面直書**：右欄 `但使龍城飛將在` ／ 左欄 `不教胡馬度陰山`（下句首字：**但**）
- **水墨意象**：上方秦漢明月照耀陰山與長城烽火台、中段大漠風沙薄霧、下方遠景關隘與騎兵剪影。
- **完整 Prompt**：
```text
A single complete vertical 3:4 Tang poetry karuta playing card filling the entire frame edge-to-edge (no table background, no outer margin). Crisp matte deep pine-green border (#1d4d32) around warm cream-ivory xuan rice paper. Full-bleed ultra-faint misty monochrome grey-black Chinese sumi-e ink wash (15%-22% very pale airy low-contrast wash so text stays super clear): pale ancient moon shining over distant Yin Mountains and frontier Great Wall beacon tower along upper horizon, airy wind-swept desert mist across center, tiny distant frontier pass and horseman silhouettes far below. Centered in bold pitch-black warm Traditional Chinese kaishu brush calligraphy (vertical top-to-bottom, right-to-left, two columns, exact Traditional characters, no typos, no red seal): right column "但使龍城飛將在", left column "不教胡馬度陰山".
```

---

## 七、品管與課程簡報佐證檢核表（Checklist）

- [ ] **比例一致**：全部 24 張皆為直式 `3:4` 滿版成品牌（無額外桌面背景）
- [ ] **風格一致**：深松綠外框、暖米白宣紙底色、15%～22% 淡雅單色水墨濃淡統一
- [ ] **文字 100% 無誤**：逐張核對繁體字正確（特別留意 `簑`、`擷`、`鶯`、`蠟`、`燭`、`壺`、`陰` 等繁筆字無鬼畫符或誤為簡體）
- [ ] **防遮擋確認**：中央兩欄濃墨直書清晰可讀，在 `104×144 px` 縮圖下依然一眼辨認
- [ ] **課程佐證截圖**：保存「生成後原圖」＋「生圖工具操作介面（含 Prompt 與生成小圖）」截圖，供生成式 AI 期末簡報使用
