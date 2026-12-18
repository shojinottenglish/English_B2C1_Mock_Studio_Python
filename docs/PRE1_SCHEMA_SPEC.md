# 大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1）— Canonical Data & App Specification

## 1. Branding & Trademark Rules (STRICT)
- NEVER include third-party exam trademarks (`英検`, `Eiken`, `CSE`, `日本英語検定協会`, `準1級`, `準１級`, `2級`) in any user-facing text, JSON, HTML, JS, CSS, or `.gs` file!
- Official App Names:
  - Japanese full: `大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1）`
  - Japanese short: `大学中級レベル英語 模擬試験`
  - English: `English B2-C1 Mock Studio`
  - Python repo path: `/home/antigravity/shojinottenglish/English_B2C1_Mock_Studio_Python`
  - GAS app path: `/home/antigravity/shojinottenglish/GAS_Apps_Suite/21_Pre1_B2C1_Mock_GAS`
  - GAS Drive folder: `GAS_DATA_21_Pre1_B2C1_Mock`
  - `app_key`: `pre1`
  - `score_key`: `scaled` (Reading 750 + Listening 750 + Writing 750 = 2250 max, Pass threshold = 1792)

## 2. Exam Blueprint (2024+ Renewed CEFR B2–C1 Format)
- Written Time: `90` minutes
- Listening Time: `29` minutes (single broadcast)
- Total 30 original exams (`exam_01.json` .. `exam_30.json`):
  - Exams 01–11: `"difficulty": "標準"`
  - Exams 12–21: `"difficulty": "やや難"`
  - Exams 22–30: `"difficulty": "本番実戦"`

### Reading (Total 31 Questions, 4 choices each, 1-indexed `answer` in 1..4)
1. **Part 1 (`reading.part1`)**: **18 questions** (`number`: `1`..`18`)
   - Categories:
     - `vocab_verb`: 5 questions (No. 1–5)
     - `vocab_noun`: 5 questions (No. 6–10)
     - `vocab_adj_adv`: 5 questions (No. 11–15)
     - `idiom`: 3 questions (No. 16–18 — phrasal verbs & academic/business idioms)
   - Vocabulary level: Authentic CEFR B2–C1 (university intermediate: e.g., *mitigate, scrutinize, exacerbate, corroborate, proliferate, discrepancy, complacency, resilience, proliferation, ubiquitous, precarious, ambivalent, pragmatic, inadvertently, unequivocally, phase out, stem from, crack down on*).
   - Required fields per item:
     - `number` (int 1..18)
     - `category` (`"vocab_verb" | "vocab_noun" | "vocab_adj_adv" | "idiom"`)
     - `prompt` (str containing `(   )`)
     - `choices` (list of 4 unique strings)
     - `answer` (int 1..4)
     - `translation` (str, natural Japanese translation)
     - `explanation` (str, Japanese explanation covering correct answer AND all 3 distractors)
     - `key_vocab` (list of 2 objects: `{"en": "...", "ja": "...", "pos": "..."}`)

2. **Part 2 (`reading.part2`)**: **2 passages** (`label`: `"2A"` for Q19–21, `"2B"` for Q22–24; total 6 questions)
   - Each passage object:
     - `label`: `"2A"` or `"2B"`
     - `title`: str (academic/social/scientific English title)
     - `paragraphs`: list of 3 English paragraphs (~250–320 words total), containing `( 19 )`, `( 20 )`, `( 21 )` for 2A and `( 22 )`, `( 23 )`, `( 24 )` for 2B (one blank per paragraph)
     - `paragraph_translations`: list of 3 natural Japanese paragraph translations
     - `questions`: list of 3 objects:
       - `number`: int (19, 20, 21 or 22, 23, 24)
       - `choices`: list of 4 English phrases/clauses (4–9 words each, coherent contextual fit)
       - `choices_ja`: list of 4 Japanese translations
       - `answer`: int (1..4)
       - `explanation`: str (Japanese explanation of logical flow & why distractors fail)
       - `key_vocab`: list of 2 objects `{"en": "...", "ja": "...", "pos": "..."}`

3. **Part 3 (`reading.part3`)**: **2 passages** (`label`: `"3A"` with 3 questions Q25–27; `"3B"` with 4 questions Q28–31; total 7 questions)
   - Each passage object:
     - `label`: `"3A"` or `"3B"`
     - `format`: `"article"`
     - `title`: str
     - `paragraphs`: list of 3–4 paragraphs (~330–400 words) for 3A, list of 4–5 paragraphs (~450–540 words) for 3B
     - `paragraph_translations`: list of matching Japanese translations (same length as `paragraphs`)
     - `questions`: list of 3 (for 3A) or 4 (for 3B) objects:
       - `number`: int (25..27 for 3A; 28..31 for 3B)
       - `question`: str (English comprehension question)
       - `question_ja`: str (Japanese translation)
       - `choices`: list of 4 English choices
       - `choices_ja`: list of 4 Japanese translations
       - `answer`: int (1..4)
       - `evidence`: str (English/Japanese pointer to exact paragraph & sentence supporting answer)
       - `explanation`: str (Japanese explanation)
       - `key_vocab`: list of 2 objects `{"en": "...", "ja": "...", "pos": "..."}`

### Writing (Total 2 Tasks)
1. **Summary (`writing.summary`)**:
   - `label`: `"大問4：英文要約"`
   - `instruction_en`: `"Read the article below and summarize it in your own words as far as possible in English. Suggested length: 60–70 words."`
   - `instruction_ja`: `"次の英文を読み、その内容をできる限り自分の言葉を使って英語で要約しなさい。語数の目安は60〜70語です。"`
   - `word_limit`: `{"min": 60, "max": 70}`
   - `source_paragraphs`: list of 3 English paragraphs (~185–225 words total: P1 background/topic, P2 advantages/arguments for, P3 challenges/drawbacks)
   - `source_translations`: list of 3 Japanese translations
   - `key_points`: list of 3 objects: `{"paragraph": 1|2|3, "point_ja": "...", "keywords": ["...", "...", "..."]}`
   - `model_answer`: str (**STRICTLY 60–70 words**, paraphrased without 5+ word verbatim copying from source!)
   - `model_answer_ja`: str
   - `explanation`: str
   - `useful_expressions`: list of 4 objects `{"en": "...", "ja": "..."}`

2. **Essay (`writing.essay`)**:
   - `label`: `"大問5：意見論述（エッセイ）"`
   - `instruction_en`: `"Write an essay on the given TOPIC. Use TWO of the POINTS below to support your answer. Structure: introduction, main body, and conclusion. Suggested length: 120–150 words."`
   - `instruction_ja`: `"与えられたTOPICについてエッセイを書きなさい。以下のPOINTSのうち2つを使って理由を述べ、序論・本論・結論の構成でまとめなさい。語数の目安は120〜150語です。"`
   - `word_limit`: `{"min": 120, "max": 150}`
   - `topic`: str (formal `Agree or disagree: ...` or `Should ...?` prompt)
   - `topic_ja`: str
   - `points`: list of **4** concise English point nouns/phrases (e.g., `["Economic growth", "Environmental impact", "Public safety", "Technological innovation"]`)
   - `model_answer_agree`: str (**STRICTLY 120–150 words**, 4 paragraphs separated by `\n\n`: Intro, Body 1, Body 2, Conclusion; incorporates 2 of the 4 POINTS)
   - `model_answer_agree_ja`: str
   - `model_answer_disagree`: str (**STRICTLY 120–150 words**, 4 paragraphs separated by `\n\n`; incorporates 2 of the 4 POINTS)
   - `model_answer_disagree_ja`: str
   - `explanation`: str
   - `useful_expressions`: list of 4 objects `{"en": "...", "ja": "..."}`

### Listening (Total 29 Questions, 4 choices each, 1-indexed `answer` in 1..4)
1. **Part 1 (`listening.part1`)**: **12 dialogues** (`number`: `1`..`12`)
   - Each item:
     - `number`: int (1..12)
     - `dialogue`: list of 4–6 turn objects `{"speaker": "Woman"|"Man", "text": "...", "ja": "..."}`
     - `question`: str
     - `question_ja`: str
     - `choices`: list of 4 English options
     - `choices_ja`: list of 4 Japanese translations
     - `answer`: int (1..4)
     - `explanation`: str
     - `key_vocab`: list of 2 objects `{"en": "...", "ja": "...", "pos": "..."}`

2. **Part 2 (`listening.part2`)**: **6 passages** (`label`: `"A"`..`"F"`, 2 questions per passage -> numbers `13`..`24`, total 12 questions)
   - Each passage object:
     - `label`: `"A"` | `"B"` | `"C"` | `"D"` | `"E"` | `"F"`
     - `title`: str
     - `speaker_gender`: `"female"` | `"male"` (alternate)
     - `passage`: str (~115–155 words academic/historical/scientific/cultural monologue)
     - `passage_ja`: str
     - `questions`: list of 2 objects:
       - `number`: int (A:13-14, B:15-16, C:17-18, D:19-20, E:21-22, F:23-24)
       - `question`: str
       - `question_ja`: str
       - `choices`: list of 4 English options
       - `choices_ja`: list of 4 Japanese translations
       - `answer`: int (1..4)
       - `explanation`: str
       - `key_vocab`: list of 2 objects `{"en": "...", "ja": "...", "pos": "..."}`

3. **Part 3 (`listening.part3`)**: **5 Real-Life items** (`number`: `25`..`29`)
   - Each item:
     - `number`: int (25..29)
     - `situation`: str (printed English situation, 2–3 sentences, e.g., `"You want to enroll in an evening photography workshop..."`)
     - `situation_ja`: str
     - `question`: str (printed English question, e.g., `"What should you do first?"`)
     - `question_ja`: str
     - `speaker_gender`: `"female"` | `"male"`
     - `announcement`: str (spoken announcement/voicemail/guidance ~90–130 words with specific schedules/conditions/exceptions)
     - `announcement_ja`: str
     - `choices`: list of 4 English options
     - `choices_ja`: list of 4 Japanese translations
     - `answer`: int (1..4)
     - `explanation`: str
     - `key_vocab`: list of 2 objects `{"en": "...", "ja": "...", "pos": "..."}`

## 3. 30-Exam Unique Theme Allocation (Zero Topic Overlap Across Workers)
- **Batch 1 (Exams 01–05)** [標準]:
  - `exam_01`: 海洋プラスチック対策・リモートワーク経済・古代建築保存・AI医療診断
  - `exam_02`: 再生可能エネルギー蓄電・都市緑化とメンタルヘルス・少数言語の継承・宇宙デブリ問題
  - `exam_03`: バイオミミクリ（生体模倣）・食品ロス削減政策・キャッシュレス社会・深海生態系探査
  - `exam_04`: 行動経済学とナッジ・自動運転と法整備・伝統工芸のデジタル化・睡眠と記憶定着
  - `exam_05`: マイクロプラスチックと食物連鎖・ワークライフバランスと週4日勤務・古代シルクロード交易・微生物と腸内環境
- **Batch 2 (Exams 06–10)** [標準]:
  - `exam_06`: 循環型ファッション・高齢化とロボティクス・絶滅危惧種の再導入・SNSとフェイクニュース対策
  - `exam_07`: 水素エネルギー輸送・博物館のデジタルアーカイブ・都市部の熱島現象緩和・多言語教育と認知機能
  - `exam_08`: 垂直農業（バーティカルファーミング）・オンライン高等教育・サンゴ礁修復技術・デジタルプライバシー規制
  - `exam_09`: 炭素回収・貯留（CCS）・音楽療法の臨床効果・古代マヤの水利技術・シェアリングエコノミーと観光
  - `exam_10`: 代替タンパク質（培養肉）・気候難民と国際協調・神経可塑性と生涯学習・地方鉄道と地域再生
- **Batch 3 (Exams 11–15)** [11: 標準, 12–15: やや難]:
  - `exam_11`: 森林再生とドローン植林・ギグエコノミーと労働保護・初期印刷術と科学革命・光害が生態系に与える影響
  - `exam_12`: 量子暗号通信の基礎・市民科学（シチズンサイエンス）・都市河川の自然再生・生成AIと著作権法
  - `exam_13`: 地熱発電の可能性・共感の心理学とVR・古代ローマのコンクリート技術・抗生物質耐性菌問題
  - `exam_14`: 海洋酸性化と貝類養殖・ユニバーサルデザイン都市・アルゴリズム採用の倫理・渡り鳥の磁場感知能力
  - `exam_15`: 核融合エネルギー研究・デジタルデトックスと集中力・中世のギルド制度と経済・希少金属リサイクル
- **Batch 4 (Exams 16–20)** [やや難]:
  - `exam_16`: 合成生物学と医薬品開発・観光公害（オーバーツーリズム）対策・古代エジプトの医療記録・スマートグリッドと防災
  - `exam_17`: 土壌微生物と炭素隔離・金融リテラシー教育・言語の進化と音声変化・極地氷床の融解と海流
  - `exam_18`: 脳コンピュータインターフェース・国際貿易とサプライチェーン強靭化・江戸時代の循環型社会・外来種管理と生態系保全
  - `exam_19`: バイオプラスチックの限界と展望・メディアリテラシーと報道倫理・古代インカの道路網・宇宙農業と閉鎖生態系
  - `exam_20`: ペロブスカイト太陽電池・労働市場の自動化とリスキリング・動物行動学における道具使用・都市の騒音公害と健康
- **Batch 5 (Exams 21–25)** [21: やや難, 22–25: 本番実戦]:
  - `exam_21`: 遺伝子編集（CRISPR）と農業・国際課税とデジタル企業・産業革命期の公衆衛生・サンゴと共生藻類の適応
  - `exam_22`: サーキュラーエコノミーと製品寿命・データ主権と越境移転・古代ギリシャの民主制と弁論・火山灰と気候変動史
  - `exam_23`: エコツアーの功罪・中央銀行デジタル通貨（CBDC）・記憶の変容と目撃証言・極限環境微生物の産業応用
  - `exam_24`: 藻類バイオ燃料・知的財産権と発展途上国医療・大航海時代の航海術革新・都市野生動物との共生
  - `exam_25`: 脱炭素鉄鋼（グリーンスチール）・選挙制度と市民参加・認知バイアスと意思決定・氷河期の人類移動
- **Batch 6 (Exams 26–30)** [本番実戦]:
  - `exam_26`: 予防医療とウェアラブル技術・国際宇宙法の課題・ルネサンス期の科学と芸術・熱帯雨林の林冠生態系
  - `exam_27`: 淡水化技術とエネルギー負荷・多文化共生社会と言語政策・プラセボ効果の神経科学・海洋温度差発電
  - `exam_28`: バッテリーリサイクルとEV普及・公共空間とコミュニティ形成・古代メソポタミアの法典・菌根菌ネットワークと森林
  - `exam_29`: AIによる気候予測モデル・フェアトレードとサプライチェーン透明性・視覚芸術と脳の情報処理・湿地帯の洪水緩和機能
  - `exam_30`: 次世代抗菌ペプチド研究・人口減少社会のインフラ維持・翻訳の歴史と文化交流・地球規模の生物多様性条約
