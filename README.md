# Slitherlink Solver

โปรเจควิชา 2110477 AI (ดูแผนทั้งหมดใน [docs/project-plan.md](docs/project-plan.md))

```bash
pip install -r requirements.txt
python -m pytest -q                                   # 183 tests
python solve.py puzzles/samples/10x10_s1.txt          # CSP (ค่าเริ่มต้น)
python solve.py puzzles/samples/7x7_s1.txt --solver dfs
python solve.py puzzles/samples/7x7_s1.txt --level prop --heuristic static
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
- `unique_puzzle(R, C, seed)` ลด clue ทีละช่องโดยยังเหลือคำตอบเดียว (10×10 ใช้เวลาราว 10–20 วินาที)
- `solvers.csp.count_solutions(puzzle, limit=2)` ใช้เช็กว่าโจทย์มีคำตอบเดียวหรือไม่
- ชุดโจทย์จริงสำหรับการทดลองควรมาจาก Loopy (คนที่ 3) ส่วน `puzzles/samples/` เป็นโจทย์ที่ generator สร้าง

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

## โครงสร้าง
```
core/      grid.py (Puzzle, edge key, Grid, render) · checker.py · result.py · generate.py
solvers/   dfs.py · csp.py · __init__.py (registry)
tests/     test_core.py · test_solvers.py
puzzles/samples/   โจทย์ตัวอย่าง (คำตอบเดียว)
solve.py   CLI
```
