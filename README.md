# Slitherlink Solver

โปรเจควิชา 2110477 AI (ดูแผนทั้งหมดใน [docs/project-plan.md](docs/project-plan.md))

บันทึกชั่วโมงทำงาน: [docs/hours-log.md](docs/hours-log.md) · สคริปต์วิดีโอ: https://claude.ai/artifact/B9iuaX2aDA8GbDue1L2cF3 · ไฟล์สำหรับวิดีโอ: `results/video/`

```bash
pip install -r requirements.txt
python -m pytest -q                                   # 289 tests
python solve.py puzzles/samples/10x10_s1.txt          # CSP (ค่าเริ่มต้น)
python solve.py puzzles/samples/7x7_s1.txt --solver dfs
python solve.py puzzles/samples/7x7_s1.txt --level prop --heuristic static
python solve.py puzzles/samples/10x10_s1.txt --solver z3
python solve.py puzzles/samples/7x7_s1.txt --solver sa --seed 1
```

รันทุกคำสั่งจากโฟลเดอร์ `slitherlink/`

## Interface กลาง (ทุกคนใช้ร่วมกัน)

### โจทย์ — `core/grid.py`
- ไฟล์ `.txt` แถวละหนึ่งบรรทัด `.` = ช่องว่าง, `0`–`3` = clue, บรรทัดที่ขึ้นต้นด้วย `#` = comment
- `load_puzzle(path)`, `parse_puzzle(text)` คืนค่า `Puzzle` ที่มี `.clues[r][c]` ∈ {0,1,2,3,None}, `.rows`, `.cols`, `.to_text()`
- solver ทุกตัวรับ `Puzzle`, ข้อความโจทย์ หรือ list 2 มิติก็ได้

### เส้น (edge key)
| key | ความหมาย | ช่วง |
|---|---|---|
| `('H', r, c)` | เส้นแนวนอน จุด (r,c) → (r,c+1) | 0≤r≤R, 0≤c<C |
| `('V', r, c)` | เส้นแนวตั้ง จุด (r,c) → (r+1,c) | 0≤r<R, 0≤c≤C |

คำตอบคือ `frozenset` ของ key ที่มีเส้น

### Solver — `solvers/`
```python
from solvers import get_solver
result = get_solver("csp")(puzzle, timeout=60, on_step=None, **options)
result.status      # "solved" | "unsat" | "timeout"
result.edges       # frozenset ของ edge key หรือ None
result.time, result.nodes, result.backtracks, result.stats
result.as_row()    # dict แบบแบน สำหรับเขียน CSV
```
**คนที่ 2:** สร้าง `solvers/z3_solver.py` และ `solvers/sa.py` ให้มี `solve(puzzle, *, timeout=60.0, on_step=None, ...) -> SolveResult` (ดู `core/result.py`) ใน registry ลงทะเบียนชื่อ `"z3"` และ `"sa"` ไว้ให้แล้ว

### ตรวจคำตอบ — `core/checker.py`
- `check_solution(puzzle, edges)` คืน `CheckResult(ok, errors)`
- `find_loops(edges)` คืน list ของ connected components (แต่ละอันเป็น list ของ edge key) → **คนที่ 2 ใช้ตัดวงย่อยใน z3 ได้เลย**

### Animation — `on_step(kind, edge_key, value)`
solver เรียก callback ทุกครั้งที่ state เปลี่ยน (**คนที่ 3** ใช้ replay ได้)
- `"decide"` search เลือกค่า (branch) · `"infer"` propagation อนุมานได้ · `"undo"` backtrack ลบค่า (value = None)
- `core.grid.render_ascii(puzzle, edges, crossed)` วาดแบบ text ใช้ debug ได้

### โจทย์ทดสอบ — `core/generate.py`
- `random_puzzle(R, C, seed, keep)` สร้างโจทย์พร้อมคำตอบที่รู้แน่นอน (อาจมีหลายคำตอบ)
- `unique_puzzle(R, C, seed, easy=False)` ลด clue ทีละช่องโดยยังเหลือคำตอบเดียว (hard) หรือลดเฉพาะเท่าที่ propagation ยังแก้ได้โดยไม่ต้อง branch (`easy=True`)
- `solvers.csp.count_solutions(puzzle, limit=2)` ใช้เช็กว่าโจทย์มีคำตอบเดียวหรือไม่
- `puzzles/samples/` เป็น fixture ของ test ส่วนชุด benchmark อยู่ในหัวข้อ "ชุดโจทย์" ด้านล่าง

## Solvers ของคนที่ 1

| solver | options | คำอธิบาย |
|---|---|---|
| `dfs` | `check="partial"` (ค่าเริ่มต้น) / `"leaf"` | DFS ตามลำดับตายตัว ลอง 0 ก่อน 1 · partial = เช็กเฉพาะช่องและจุดที่ติดกับเส้นที่เพิ่งกำหนด · leaf = generate-and-test |
| `csp` | `level="bt"/"fc"/"prop"/"full"` | bt = เช็ก consistency อย่างเดียว · fc = forward checking · prop = กฎ cell/vertex จนถึง fixpoint · full = prop + closed-loop pruning |
| | `heuristic="static"/"mrv"` | static = ลำดับอ่าน · mrv = fail-first เลือก clue/จุดที่เหลือวิธีเติมน้อยที่สุด |

ค่าเริ่มต้นของ CSP คือ `full` + `mrv` + ลอง 0 ก่อน

### ผลเบื้องต้น (โจทย์ที่มีคำตอบเดียวจาก generator, timeout 20 วินาที)

โจทย์ 10×10 seed 1 (clue 33/100 ช่อง):

| วิธี | ผล | nodes | เวลา |
|---|---|---|---|
| dfs[partial] | timeout | >11.4M | >20s |
| csp[bt,mrv] | timeout | >2.7M | >20s |
| csp[fc,mrv] | timeout | >1.4M | >20s |
| csp[prop,mrv] | timeout | >586K | >20s |
| csp[full,mrv] | solved | 13,941 | 0.4s |

ชุด benchmark 12 ข้อ (7×7) + 8 ข้อ (10×10) ด้วย `full`: แก้ได้ครบทุกข้อ ใช้เวลารวมราว 1 วินาที ส่วน `prop` แก้ 10×10 ได้ 7 จาก 8 ข้อ ใช้เวลารวม 32–50 วินาที

ข้อสังเกตสำหรับวิดีโอ
- กฎ closed-loop pruning ช่วยมากที่สุด ทำให้ 10×10 จาก timeout กลายเป็นแก้ได้ในไม่ถึง 1 วินาที
- MRV แบบตรงตัวใช้ไม่ได้กับปัญหานี้ เพราะหลัง propagation ทุกเส้นที่ยังไม่กำหนดค่าเหลือ 2 ค่าเท่ากันหมด จึงต้องวัดที่ constraint แทน
- ลอง 0 ก่อนดีกว่าลอง 1 ก่อน
- โจทย์ตัวอย่าง `3.. / .2. / ..1` ใน md **มีหลายคำตอบ** ไม่ควรใช้เป็นโจทย์ในวิดีโอ

## ชุดโจทย์ (คนที่ 3) — `puzzles/`, `tools/dataset.py`

รวม 130 ข้อ ทุกข้อมีคำตอบเดียว รายชื่อทั้งหมดอยู่ใน `puzzles/index.csv` ไฟล์ CSV นี้มีคอลัมน์ `file, rows, cols, difficulty, source, clues, loopy` คนที่ 2 ใช้วนรันการทดลองได้เลย และใช้คอลัมน์ `source` แยกได้ว่าโจทย์มาจากแหล่งไหน

| ชุด | ไฟล์ | จำนวน | ที่มา |
|---|---|---|---|
| **Loopy** | `loopy_easy_NN`, `loopy_hard_NN` | 5×5, 7×7, 10×10 อย่างละ 10 + 10 = 60 | ตัวสร้างโจทย์ของ Loopy จริง (Simon Tatham's Puzzles) ID ต้นฉบับอยู่ใน `puzzles/loopy_ids.txt` |
| generator | `easy_NN`, `hard_NN` | 5×5, 7×7, 10×10 อย่างละ 10 + 10 และ 15×15 อย่างละ 5 + 5 = 70 | `core.generate.unique_puzzle` |

จำนวน node ที่ CSP `full` ใช้ (median, ขนาด 5 / 7 / 10):

| ระดับ | generator | Loopy |
|---|---|---|
| easy | 0 / 0 / 0 (ลด clue ตราบที่ propagation ยังแก้ได้เองทั้งหมด) | 8 / 43 / 236 |
| hard | 12 / 48 / 546 (clue น้อยที่สุดที่ยังมีคำตอบเดียว) | 40 / 128 / 1,053 (สูงสุด 26K nodes, 0.7 วินาที) |

15×15 ของ generator ระดับ hard ใช้ 1.3K–150K nodes ใช้เวลาไม่เกินราว 5 วินาที

ข้อสังเกต: "easy" ของ Loopy ยังต้อง branch เพราะ Loopy มีกฎอนุมานมากกว่า CSP ของเรา (เช่นกฎมุมหรือกฎช่อง 3 ที่อยู่ติดกัน) ส่วน "hard" ของ Loopy ยากกว่า hard ของ generator ราว 2–3 เท่า

ถ้าจะสร้างโจทย์จาก Loopy เพิ่ม ใช้ `tools/loopygen/` ซึ่งต้องใช้ source ของ Simon Tatham's Puzzles และ gcc บน Linux หรือ WSL ดูวิธีใช้ในหัวไฟล์ `run.sh`

หัวไฟล์ของแต่ละโจทย์มี `# loopy: <game ID>` ซึ่งเอาไปวางในเกม Loopy จริงเพื่อเล่นหรือถ่ายภาพได้ (Game → Specific… หรือ [เวอร์ชันเว็บ](https://www.chiark.greenend.org.uk/~sgtatham/puzzles/js/loopy.html))

```bash
python -m tools.dataset generate --sizes 5 7 10 --count 10   # สร้างเพิ่ม
python -m tools.dataset import-loopy ids.txt                 # นำเข้า game ID จาก Loopy (บรรทัดละ 1 ID)
python -m tools.dataset index                                # สร้าง index.csv ใหม่
```
`core/loopy.py` ใช้แปลงไปมาระหว่าง game ID ของ Loopy กับ `Puzzle` (`parse_loopy_id`, `to_loopy_id`)

## Visualizer และ animation (คนที่ 3) — `viz/`

```bash
# ภาพนิ่ง: โจทย์ หรือโจทย์ + คำตอบ (.png/.svg/.pdf)
python -m viz.board puzzles/7x7/hard_06.txt --solver csp --out results/board.png

# animation หลาย solver วางเทียบกัน ทุกช่องเล่นด้วยความเร็วเท่ากัน (.gif หรือ .mp4)
python -m viz.animate puzzles/7x7/hard_06.txt --solvers dfs csp --out results/anim/dfs_vs_csp_7x7.gif --node-limit 300000
python -m viz.animate puzzles/7x7/hard_10.txt --solvers csp:level=bt csp:level=fc csp:level=prop csp:level=full --out results/anim/ablation_7x7.gif
python -m viz.animate puzzles/7x7/easy_01.txt --solvers csp --speed 2 --out results/anim/propagation_only_7x7.gif
```
- สี: น้ำเงิน = search เลือกเอง · เขียวอมฟ้า = propagation อนุมานได้ · แดงเส้นประ = backtrack ลบทิ้ง · × = รู้แล้วว่าไม่มีเส้น · ดำ = คำตอบสุดท้าย (ชุดสีผ่านการตรวจ colorblind-safe)
- solver ที่ยังแก้ไม่เสร็จเมื่อ animation จบ จะขึ้นว่า "still searching… (solves after N nodes)"
- ถ้าจะ export เป็น `.mp4` ต้องมี ffmpeg (`pip install imageio-ffmpeg`) ส่วน `.gif` ใช้ได้ทันที
- **สำหรับคนที่ 2 (ส่วน z3):** เก็บ `find_loops(model_edges)` ของทุกรอบไว้ใน list แล้วเรียก `viz.animate.animate_loop_cuts(puzzle, iterations, "results/anim/z3.gif")` จะได้ภาพที่วงย่อยแต่ละวงมีสีต่างกัน ส่วน `viz.board.save_board(puzzle, path, loops=...)` ใช้ทำภาพนิ่ง

## Neuro-symbolic: อ่านโจทย์จากภาพ (คนที่ 3, stretch) — `vision/`

```
ภาพ ──► OpenCV หาจุด + แก้มุมเอียง ──► ตัดภาพทีละช่อง ──► CNN {blank,0,1,2,3} + confidence ──► solver
                                                                                          │
              ถ้าไม่มีคำตอบ / มีหลายคำตอบ = CNN อ่านผิด ◄────────────────────────────────────┘
              → ลองเปลี่ยนช่องที่ CNN มั่นใจน้อยที่สุดเป็นค่าที่น่าจะเป็นรองลงมา เรียงตาม likelihood รวม
                จนได้คำตอบเดียว → วาดคำตอบทับภาพ
```

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu124   # หรือรุ่น CPU
python -m vision.pipeline photo.jpg --out solved.png                   # ใช้กับภาพจริง
python -m vision.demo puzzles/10x10/easy_07.txt --cell 18 --seed 6 --out results/vision_demo.png
python -m vision.model train                                           # เทรนใหม่ (~45 วินาทีบน GPU)
python -m vision.eval                                                  # การทดลอง 3 ชุด → results/vision_*.csv
```

- **ข้อมูลเทรน:** render ช่องตัวเลขเองจากฟอนต์ในเครื่อง 23 แบบ ไม่ต้องหา dataset ใส่ noise, blur, หมุน, ความละเอียดต่ำ และเศษจุดหรือเส้นตามขอบ ส่วนฟอนต์ DejaVu แยกเก็บไว้ใช้ทดสอบเท่านั้น
- **โมเดล:** CNN 3 ชั้น (`vision/cellnet.pt` commit ไว้แล้ว) ได้ accuracy กับฟอนต์ที่ไม่เคยเห็น 99.65%
- **ภาพทดสอบ:** render โจทย์ใน `puzzles/` เป็นภาพ 3 แบบ คือหน้าจอ, Loopy (มีเส้นจาง) และภาพถ่าย (เอียง, แสงไม่เท่ากัน, เบลอ, noise) การตรวจหาตารางผ่าน 1,200/1,200 ภาพ

**ผลการทดลอง** (โจทย์ ≤10×10 จำนวน 60 ข้อ, ฟอนต์ที่ไม่เคยเห็น)

| | ภาพหน้าจอ / Loopy | ภาพถ่าย 22 px/ช่อง | ภาพถ่าย 18 px/ช่อง |
|---|---|---|---|
| CNN อ่านถูกทุกช่อง | 60/60 | 58/60 | 23/60 |
| CNN + solver ซ่อม | 60/60 | **60/60** | **42/60** (ซ่อมได้ 19, ได้คำตอบผิด 9, ยอมแพ้ 9) |

ทดลองใส่ clue ผิดโดยสุ่ม 1 ช่อง จำนวน 600 ครั้ง: solver ตรวจจับได้ **75%** (แก้ไม่ได้ 61.5%, มีหลายคำตอบ 13.5%) · ไม่มีผลต่อคำตอบ 19% · พลาดไม่รู้ตัว 5% (ได้คำตอบเดียวแต่ผิด)

จุดอ่อนที่ควรพูดในวิดีโอ: solver ยอมรับการอ่านใดก็ตามที่มีคำตอบเดียว ถ้าการอ่านแบบผิดบังเอิญมีคำตอบเดียวก็จะผ่านไปได้ (9 ข้อที่ 18 px) ทั้งหมดนี้เป็นภาพ render ยังไม่ได้ทดสอบกับภาพถ่ายจริงจากกล้อง

## Solvers และการทดลองของคนที่ 2

| solver | options | คำอธิบาย |
|---|---|---|
| `z3` | `cut="all"` (ค่าเริ่มต้น) / `"one"` / `"naive"` | z3 แก้ constraint ของ clue กับ degree (PbEq / AtMost) แล้วใช้ lazy loop elimination ถ้าได้หลายวงก็เพิ่ม cut แล้วถามใหม่ · all = ตัดทุกวงย่อย · one = ตัดเฉพาะวงที่เล็กที่สุด · `record=True` เก็บทุกรอบไว้ใน `stats["history"]` |
| `sa` | `move="cell"` (ค่าเริ่มต้น) / `"edge"` | Simulated Annealing · cell = สลับเส้นทั้ง 4 ด้านของช่อง ทำให้เส้นเป็นขอบของกลุ่มช่องเสมอ จึงไม่มีปลายเส้นค้าง · edge = สลับทีละเส้น ไว้เทียบ |
| | `alpha`, `beta`, `t_start`, `t_end`, `cooling`, `seed`, `max_steps` | cost = Σ\|clue error\| + α·(จุดที่ degree ผิด) + β·\|จำนวนวง − 1\| · cooling แบบ geometric แล้ว reheat จาก state ที่ดีที่สุด |

### ⚠️ cut `Not(And(loop))` ในแผน (หัวข้อ 4.3) ผิดในบางกรณี
ถ้า z3 ให้คำตอบเป็น "วงจริง L + วงเกิน L2 ในโซนช่องว่าง" การห้าม `And(L)` จะห้ามคำตอบจริงไปด้วย แล้ว z3 อาจตอบ unsat ผิดๆ
cut ที่ใช้จริงคือ **"ถ้าเส้นของ L ครบทุกเส้น เส้นอื่นทั้งหมดต้องเป็น 0"** (`Implies(And(L), Not(Or(อื่นๆ)))`) ซึ่งถูกเสมอ เพราะ degree ≤ 2 ทำให้วงปิดไปต่อกับอะไรไม่ได้อีก
ยังเก็บแบบเดิมไว้เป็น `cut="naive"` และมี test ที่แสดงว่ามันห้ามคำตอบจริงได้ (`test_loop_cut_is_sound_but_naive_cut_is_not`) ใช้เป็นประเด็นในวิดีโอได้

### รันการทดลอง
```bash
python -m experiments.run                 # ทุก solver × ชุดโจทย์ puzzles/<R>x<C>/ → results/results.csv (~35 นาที บน 2 core)
python -m experiments.run --quick         # ลองเร็วๆ: แค่ 5×5 + 7×7, timeout 10s
python -m experiments.plot                # กราฟ .png + summary.md ใน results/
python -m experiments.z3_demo puzzles/7x7/hard_01.txt     # โชว์ z3 ตัดวงย่อยทีละรอบเป็น text
python -m experiments.z3_demo puzzles/10x10/hard_01.txt --quiet --gif results/anim/z3_10x10.gif   # เป็น GIF (viz ของคนที่ 3)
```
- solver spec เขียนแบบ `name:key=value,...` เช่น `--solvers dfs "csp:level=prop" "z3:cut=one" "sa:beta=4"`
- ทุก run แยก process และถูก kill ถ้าเกินเวลา · `--jobs N` รันพร้อมกัน N ตัว (ถ้าจะเทียบเวลาให้ไม่เกินจำนวน core)
- เลือกโจทย์บางส่วนได้ด้วย `--puzzles "puzzles/10x10/hard_*.txt"` · คอลัมน์ `level` อ่านจาก `# difficulty:` ในหัวไฟล์
- ถ้าในไฟล์มีบรรทัด `# solution: H,0,1 V,2,3 ...` คอลัมน์ `matches_known` จะบอกว่าตรงกับคำตอบนั้นไหม
- **คนที่ 3 (animation):** z3 เรียก `on_step` ทุกรอบ (UNDO คำตอบเก่า → INFER คำตอบใหม่) ส่วน SA เรียก DECIDE/UNDO ทุกครั้งที่เส้นเปลี่ยน replay แบบเดียวกับ DFS/CSP ได้เลย

### ผลการทดลอง (`results/`, timeout 60s, SA 20s)

ชุดโจทย์แยกเป็น 3 กลุ่ม แต่ละกลุ่มมีโฟลเดอร์ผลของตัวเอง (CSV + กราฟ + `summary.md`)

| กลุ่ม | โฟลเดอร์ผล | สั่งรัน |
|---|---|---|
| generator 5×5–10×10 (60 ข้อ) | `results/` | `python -m experiments.run --skip --max-size 10 --puzzles "puzzles/*x*/[eh]*.txt"` |
| Loopy จริง 5×5–10×10 (60 ข้อ) | `results/loopy/` | `python -m experiments.run --skip --puzzles "puzzles/*x*/loopy_*.txt" --out results/loopy/results.csv` |
| generator 15×15 (10 ข้อ) | `results/15x15/` | `python -m experiments.run --skip --puzzles "puzzles/15x15/*.txt" --out results/15x15/results.csv` |

ตารางด้านล่างเป็นของกลุ่ม generator ส่วนผลกลุ่มอื่นสรุปไว้ต่อจากตาราง

| solver | 5×5 solved | 7×7 solved | 10×10 solved | 5×5 median time* | 7×7 median time* | 10×10 median time* |
|---|---|---|---|---|---|---|
| DFS | 20/20 | 20/20 | 18/20 | 0.001s | 0.006s | 0.118s |
| CSP bt | 20/20 | 20/20 | 18/20 | 0.001s | 0.004s | 0.088s |
| CSP fc | 20/20 | 20/20 | 17/20 | 0.001s | 0.002s | 0.025s |
| CSP prop | 20/20 | 20/20 | 19/20 | 0.000s | 0.001s | 0.010s |
| CSP full | 20/20 | 20/20 | 20/20 | 0.000s | 0.001s | 0.001s |
| z3 (cut all) | 20/20 | 20/20 | 20/20 | 0.022s | 0.040s | 0.089s |
| z3 (cut one) | 20/20 | 20/20 | 20/20 | 0.022s | 0.052s | 0.117s |
| SA cell-flip | 20/20 | 18/20 | 1/20 | 0.182s | 1.137s | 4.859s |
| SA edge-flip | 13/20 | 0/20 | 0/20 | 5.342s | timeout | timeout |

\* median over solved runs only

wrong answers: 0 · unsat answers: 0 (every dataset puzzle has exactly one answer, so both should be 0)

**Loopy จริง (`results/loopy/summary.md`):** CSP full และ z3 แก้ได้ครบ 60/60 · SA cell-flip แก้ 10×10 ได้ 0/20 · Loopy hard 10×10 ค่ามัธยฐานของ DFS ≈ 500,000 node ส่วน CSP full 983 node · z3 ตัดวงย่อยค่ามัธยฐาน 2 / 2 / 3 รอบ (มากสุด 7)

**15×15 (`results/15x15/summary.md`):** DFS แก้ได้ 1/10 · bt 2/10 · fc 3/10 · prop 3/10 · **CSP full 10/10 · z3 10/10** · SA 0/10 · ในโจทย์ hard CSP full ใช้เวลา 0.03–4.0 วินาที ส่วน z3 ใช้ 0.36–1.5 วินาที ค่ามัธยฐานของ z3 ช้ากว่า แต่กรณีแย่สุดดีกว่า และ z3 ตัดวงย่อย 7–35 รอบ

![time](results/time_vs_size.png)
![nodes](results/nodes.png)
![success](results/success_rate.png)

ข้อสังเกตสำหรับวิดีโอ
- **propagation ลด node ได้เป็นขั้นบันได:** โจทย์ hard 10×10 ค่ามัธยฐานของ DFS ≈ 548,000 → bt ≈ 274,000 → fc ≈ 71,000 → prop ≈ 10,700 → full 546 node (ข้อที่ timeout นับ node ที่ไปถึง) มีแค่ CSP full กับ z3 ที่แก้ได้ครบทุกข้อ ส่วนโจทย์ easy นั้น CSP full ใช้ 0 node คือ propagation อย่างเดียวก็แก้ได้ (`nodes.png`)
- **z3 เวลาสม่ำเสมอที่สุด:** ที่ ≤10×10 CSP full ที่เขียนเองเร็วกว่า เพราะ z3 มี overhead ตอนสร้าง model และต้องเรียกซ้ำหลายรอบ แต่ที่ 15×15 hard กรณีแย่สุดของ z3 (1.5 วินาที) ดีกว่า CSP full (4.0 วินาที)
- **ตัดวงย่อยไม่กี่รอบ:** ค่ามัธยฐาน 1 / 2 / 4 รอบที่ 5×5 / 7×7 / 10×10 (มากสุด 17) ถ้าใช้ cut="one" ค่ามัธยฐานเป็น 1 / 4.5 / 9 และบางข้อต้องใช้ถึง 92 รอบ (`z3_rounds.png`)
- **SA: การออกแบบ move สำคัญมาก:** cell-flip แก้ 7×7 ได้ 18/20 ส่วน edge-flip แก้ได้ 0/20 เพราะ edge-flip ทำให้มีปลายเส้นค้างตลอด แต่ที่ 10×10 แม้ cell-flip ก็แก้ได้แค่ 1/20 (`sa_cost.png`)
- **สมมติฐาน "SA ติดแบบหลายวง" ไม่จริงที่ β=2:** ทุกข้อที่ SA ล้มเหลว state ที่ดีที่สุดเป็นวงเดียวแต่ clue ผิด 1–4 ช่อง
- **ปรับ β (โจทย์ hard, 20s, `results/sa_beta/`):** β=0.5 แก้ 10×10 ได้ 1/10 และในข้อที่ล้มเหลว 6 จาก 9 ข้อ state ที่ดีที่สุดมี**หลายวง** · β=1 ติดหลายวง 1 จาก 10 ข้อ · β=2 และ β=4 แก้ได้ 0/10 แต่ state ที่ดีที่สุดเป็นวงเดียว clue ผิด 2 ช่อง สรุปได้ว่า β ต่ำจะติดกับดักหลายวง ส่วน β สูงจะไปติดที่ clue แทน ไม่ว่าแบบไหนก็ยังแก้ global constraint ไม่ได้

## โครงสร้าง
```
core/      grid.py (Puzzle, edge key, Grid, render) · checker.py · result.py · generate.py · loopy.py
solvers/   dfs.py · csp.py · z3_solver.py · sa.py · __init__.py (registry)
viz/       board.py (ภาพนิ่ง) · animate.py (animation, z3 loop cuts)
vision/    synth.py · grid_detect.py · model.py (+ cellnet.pt) · pipeline.py · demo.py · eval.py
tools/     dataset.py (สร้าง/นำเข้าโจทย์, index.csv) · loopygen/ (ตัวสร้างโจทย์ Loopy จริง)
experiments/  run.py · plot.py · z3_demo.py
puzzles/   <R>x<C>/ ชุด benchmark · loopy_ids.txt · samples/ fixture ของ test · index.csv
results/   results.csv · *.png · summary.md · sa_beta/
tests/     test_core.py · test_solvers.py · test_data_viz.py · test_vision.py · test_person2.py
solve.py   CLI
```
