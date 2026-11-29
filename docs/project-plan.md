# Slitherlink Solver: จาก Blind Search สู่ Neuro-Symbolic AI

> โปรเจคกลุ่ม วิชา 2110477 Artificial Intelligence (1/2026)
> เงื่อนไข: กลุ่ม 2–3 คน · เนื้อหาจากหัวข้อ 4–9 + Neuro Symbolic AI · ทำรวมกันไม่เกิน 24 ชม. · ส่งวิดีโอไม่เกิน 10 นาทีทาง MCV
> ⚠️ หน้าเว็บวิชาไม่ได้บอกวันส่ง ให้เช็กใน MCV

---

## 1. ภาพรวม

**Slitherlink** เป็น logic puzzle ของ Nikoli บนตารางจุด (dot grid) ที่บางช่องมีตัวเลข 0–3

**กติกา**
1. ลากเส้นตามขอบระหว่างจุดให้เกิด **วงปิดวงเดียว (single loop)**
2. เส้นต้องไม่แตกแขนงและไม่ตัดกัน ทุกจุดจึงมีเส้นเข้า 0 หรือ 2 เส้นเท่านั้น
3. ตัวเลขในช่องบอกว่าช่องนั้นมีเส้นล้อมรอบกี่ด้าน ส่วนช่องว่างไม่มีเงื่อนไข

```
หน้าตาโจทย์ (ตาราง 3×3 มีจุด 4×4)
+ + + +
 3 . .
+ + + +
 . 2 .
+ + + +
 . . 1
+ + + +
```
(ดูตัวอย่างโจทย์และคำตอบที่ถูกต้องได้ที่ Wikipedia หรือเกม Loopy ใน Simon Tatham's Puzzles)

**ทำไมถึงน่าสนใจ:** การหาคำตอบของ Slitherlink พิสูจน์แล้วว่าเป็น **NP-complete** (Yato, 2000) จึงเหมาะใช้เปรียบเทียบเทคนิค search, CSP และ local search ส่วนเงื่อนไข "วงเดียว" เป็น global constraint ที่ทำให้โจทย์ยากกว่า Sudoku

**คำถามหลักของโปรเจค**
> เทคนิค AI ที่เรียนมา ตั้งแต่ blind search, CSP, local search ไปจนถึง neuro-symbolic แก้ Slitherlink ได้ดีแค่ไหน และแต่ละวิธีได้เปรียบหรือเสียเปรียบตรงไหน

---

## 2. ความเชื่อมโยงกับเนื้อหาวิชา

| หัวข้อในวิชา | ใช้ในโปรเจคยังไง | สถานะ |
|---|---|---|
| 4. Blind Search (DFS/BFS/IDS) | ใช้ DFS ไล่กำหนดค่าทีละเส้นเป็น baseline | ✅ หลัก |
| 5. Informed Search | ใช้ heuristic เลือกเส้นที่จะกำหนดก่อน (MRV, เริ่มจากช่อง 0/3) | ✅ หลัก |
| 6. CSP | สร้างโมเดล CSP แล้วแก้ด้วย backtracking + constraint propagation | ✅ **แกนหลัก** |
| 6. Hill Climbing / Simulated Annealing | ทดลองแก้ด้วย local search แล้วเทียบกับ CSP | 🟡 ทางเลือก |
| 7–9. Ant Colony / PSO / Game Playing | ไม่ใช้ เพราะไม่เข้ากับปัญหา (ดูหัวข้อ 9) | ❌ |
| Neuro Symbolic AI | ให้ z3 (symbolic) แก้ และ (stretch) ให้ CNN อ่านโจทย์จากภาพ | ✅ หลัก |

---

## 3. Problem Formulation (ใช้ร่วมกันทุกวิธี)

ตารางขนาด `R × C` ช่อง มีจุด `(R+1) × (C+1)` จุด

- **Variables:** เส้นขอบแต่ละเส้น `e ∈ {0, 1}` (1 = มีเส้น)
  - เส้นแนวนอน `H[r][c]` ต่อจุด (r,c) กับ (r,c+1) มี `(R+1) × C` เส้น
  - เส้นแนวตั้ง `V[r][c]` ต่อจุด (r,c) กับ (r+1,c) มี `R × (C+1)` เส้น
  - ตาราง 10×10 มี 220 variables เป็น search space สูงสุด 2²²⁰
- **Constraints**
  1. **Clue:** ช่องที่มีเลข k ต้องมีเส้นล้อมรอบพอดี k เส้น: `H[r][c] + H[r+1][c] + V[r][c] + V[r][c+1] = k`
  2. **Vertex degree:** ทุกจุดมีเส้นต่ออยู่ 0 หรือ 2 เส้น
  3. **Single loop:** เส้นทั้งหมดที่เป็น 1 ต้องรวมกันเป็นวงเดียวที่เชื่อมต่อกัน (global constraint)

**รูปแบบไฟล์โจทย์ (เสนอ):** ไฟล์ text แถวละหนึ่งบรรทัด ใช้ `.` แทนช่องว่าง

```
3..
.2.
..1
```

---

## 4. วิธีแก้ที่จะทำ

### 4.1 Baseline: DFS / Backtracking แบบเปล่า (หัวข้อ 4)
- กำหนดค่าเส้นทีละเส้นตามลำดับตายตัว ลอง 0 ก่อนแล้วค่อยลอง 1
- เช็ก constraint เฉพาะตอนกำหนดค่าครบแล้ว หรือเช็กแบบ partial ที่ง่ายที่สุด
- **เป้าหมาย:** แสดงให้เห็นว่า search space ระเบิด ใช้เป็นจุดเทียบ

### 4.2 CSP Solver (หัวข้อ 5–6) ⭐ แกนหลัก
- **Backtracking + forward checking:** เมื่อกำหนดค่าเส้นหนึ่ง ให้ตรวจ clue และ vertex ที่เกี่ยวข้องทันที
- **Variable ordering (heuristic):** MRV เลือกเส้นที่มีค่าที่เป็นไปได้เหลือน้อยที่สุด หรือเส้นรอบช่อง 0/3 ก่อน
- **Constraint propagation** วนใช้กฎจนไม่มีอะไรเปลี่ยน (fixpoint):
  - ช่อง `0` ทุกเส้นรอบเป็น 0
  - ช่องที่มีเส้นเป็น 1 ครบ k แล้ว เส้นที่เหลือเป็น 0
  - ช่องที่เส้นที่ยังไม่ถูกตัดออก (ยังเป็น 1 ได้) มีพอดี k เส้น เส้นเหล่านั้นทั้งหมดเป็น 1
  - จุดที่มีเส้นเข้าแล้ว 2 เส้น เส้นที่เหลือเป็น 0
  - จุดที่มีเส้นเข้า 1 เส้นและเหลือทางไปได้ทางเดียว ทางนั้นเป็น 1
  - **Closed-loop pruning:** ถ้าเติมเส้นนี้แล้วปิดเป็นวงก่อนเวลา (ยังมีเส้นอื่นอยู่) เส้นนั้นต้องเป็น 0
- **เป้าหมาย:** แสดงว่า propagation ช่วยลดจำนวน node ได้มาก และโจทย์ง่ายบางข้อแก้ได้โดยไม่ต้อง branch เลย

### 4.3 z3 SMT Solver + Lazy Loop Elimination (Neuro Symbolic ฝั่ง symbolic)
- ใส่ constraint 1–2 เป็น SMT formula
- เงื่อนไข single loop เขียนตรงๆ ได้ยาก จึงใช้ **lazy loop elimination**
  1. ให้ z3 หาคำตอบ
  2. หาวงทั้งหมดในคำตอบ ถ้าได้วงเดียวก็จบ
  3. ถ้าได้หลายวง ให้เพิ่ม constraint `Not(And(edges_of_subloop))` เพื่อห้ามวงย่อยนั้นทุกวง แล้วกลับไปข้อ 1

> ⚠️ **แก้ไขภายหลัง:** cut `Not(And(loop))` ไม่ถูกเสมอไป ถ้าคำตอบที่ได้เป็น "วงจริง + วงเกิน" cut นี้จะห้ามคำตอบจริงไปด้วย โค้ดจริงใน `solvers/z3_solver.py` จึงใช้ `Implies(And(loop), Not(Or(เส้นอื่นทั้งหมด)))` แทน ดูรายละเอียดใน README หัวข้อของคนที่ 2
- **เป้าหมาย:** เทียบความเร็วระหว่าง solver ที่เขียนเองกับ solver อุตสาหกรรม และนับว่าต้องวนตัดวงย่อยกี่รอบ

โครงร่างโค้ด:

```python
from z3 import Solver, Bool, Sum, If, Or, And, Not, sat

def solve_z3(clues):  # clues[r][c] ∈ {0,1,2,3,None}
    R, C = len(clues), len(clues[0])
    H = {(r, c): Bool(f"h_{r}_{c}") for r in range(R + 1) for c in range(C)}
    V = {(r, c): Bool(f"v_{r}_{c}") for r in range(R) for c in range(C + 1)}
    b = lambda e: If(e, 1, 0)
    s = Solver()

    for r in range(R):                      # clue constraints
        for c in range(C):
            if clues[r][c] is not None:
                s.add(Sum([b(H[r, c]), b(H[r + 1, c]), b(V[r, c]), b(V[r, c + 1])]) == clues[r][c])

    for r in range(R + 1):                  # vertex degree ∈ {0, 2}
        for c in range(C + 1):
            inc = [e for e in (H.get((r, c - 1)), H.get((r, c)),
                               V.get((r - 1, c)), V.get((r, c))) if e is not None]
            d = Sum([b(e) for e in inc])
            s.add(Or(d == 0, d == 2))

    all_edges = list(H.values()) + list(V.values())
    s.add(Or(all_edges))                    # ต้องมีเส้นอย่างน้อย 1 เส้น

    iterations = 0
    while s.check() == sat:
        iterations += 1
        m = s.model()
        on = [e for e in all_edges if m.evaluate(e, model_completion=True)]
        loops = find_loops(on)              # TODO: แยก connected components ของเส้นที่เป็น 1
        if len(loops) == 1:
            return on, iterations
        for loop in loops:                  # ห้ามวงย่อยแต่ละวง
            s.add(Not(And(loop)))
    return None, iterations
```

### 4.4 Simulated Annealing (หัวข้อ 6), ทำถ้ามีเวลา
- **State:** ค่าของเส้นทุกเส้น
- **Move:** สลับค่าเส้น 1 เส้น หรือ (ดีกว่า) สลับค่าเส้นทั้ง 4 ด้านของช่องหนึ่งพร้อมกัน ซึ่งช่วยรักษาเงื่อนไข vertex degree
- **Cost:** `Σ|clue error| + α·(จุดที่ degree ผิด) + β·(จำนวนวง − 1)`
- **เป้าหมาย:** แสดงว่า local search เจอปัญหากับ global constraint อย่าง single loop และทดลองว่าการปรับ α, β และ cooling schedule ช่วยได้แค่ไหน ยังไม่มีงานที่ใช้ SA กับ Slitherlink โดยตรง แต่มีงานที่ใช้กับ Light Up ซึ่งเป็น puzzle คล้ายกัน และ SA ทำได้ดี

### 4.5 Neuro-Symbolic Pipeline (stretch goal)
```
ภาพ puzzle ──► ตัดตาราง (OpenCV) ──► CNN อ่านเลขแต่ละช่อง {blank,0,1,2,3} ──► z3 solver ──► วาดคำตอบทับภาพ
   (neural: perception)                                                     (symbolic: reasoning)
```
- เทรน CNN เล็กๆ ด้วยภาพช่องที่ **render เอง** (หลายฟอนต์ หลายขนาด พร้อม noise) ไม่ต้องไปเก็บ dataset
- จุดที่น่าสนใจ: ถ้า CNN อ่านผิดแม้ช่องเดียว z3 มักจะบอกว่าไม่มีคำตอบ (unsat) จึงใช้ symbolic ตรวจจับความผิดของ neural ได้ เช่น ลองแก้ช่องที่ CNN มั่นใจน้อยที่สุดก่อน

---

## 5. Dataset และการทดลอง

- **ที่มาของโจทย์:** Simon Tatham's Portable Puzzle Collection มีเกม *Loopy* ซึ่งก็คือ Slitherlink สร้างโจทย์ได้หลายขนาดและหลายระดับความยาก แล้ว export เป็น game ID มาแปลงเป็นไฟล์ text ได้
- **ขนาดที่ใช้:** 5×5, 7×7, 10×10 (ถ้าไหวลอง 15×15) ขนาดละประมาณ 10–20 ข้อ แบ่งระดับ easy / hard
- **ตัวชี้วัด**
  - แก้สำเร็จหรือไม่ (ตั้ง timeout เช่น 60 วินาที)
  - เวลาที่ใช้
  - จำนวน node ที่ expand (DFS, CSP)
  - จำนวนรอบที่ต้องตัดวงย่อย (z3)
  - อัตราสำเร็จและ cost ที่ดีที่สุดที่ได้ (SA)
  - ความแม่นยำของ CNN ต่อช่อง และต่อทั้งโจทย์ (stretch)

---

## 6. ผลลัพธ์ที่จะได้

### 6.1 สิ่งที่ส่งมอบ (Deliverables)
1. **Source code** (Python) มี solver 3–4 แบบที่ใช้ interface เดียวกัน `solve(clues) -> edges`
2. **ตัวแสดงผล:** วาดโจทย์และคำตอบ และทำ **animation** ตอน solver ลากเส้นและ backtrack
3. **ตารางและกราฟผลการทดลอง**
   - เวลาที่ใช้เทียบกับขนาดตาราง (log scale) แยกตามวิธี
   - จำนวน node ที่ expand: DFS เทียบกับ CSP แบบไม่มีและมี propagation
   - Success rate ของแต่ละวิธีในแต่ละขนาด
4. **วิดีโอ** ไม่เกิน 10 นาที
5. *(stretch)* demo ถ่ายรูปโจทย์แล้วได้คำตอบ

### 6.2 ผลที่คาดไว้ (สมมติฐาน ต้องรอยืนยันจากการทดลองจริง)
| วิธี | สิ่งที่คาดว่าจะเห็น |
|---|---|
| DFS เปล่า | แก้ได้แค่ตารางเล็ก (ประมาณ 5×5) และ timeout ตั้งแต่ขนาดกลางขึ้นไป |
| CSP + propagation | จำนวน node ลดลงมากเมื่อเทียบกับ DFS โจทย์ระดับ easy อาจแก้ได้ด้วย propagation อย่างเดียว |
| z3 + lazy loop | เร็วและสม่ำเสมอที่สุดในตารางใหญ่ ส่วนใหญ่ตัดวงย่อยไม่กี่รอบ |
| Simulated Annealing | ตารางเล็กพอได้ แต่ตารางใหญ่มักติดที่คำตอบ "เกือบถูก" แบบมีหลายวง |

**ข้อสรุปที่อยากให้วิดีโอเล่า:** ความรู้เฉพาะของปัญหา (constraint, propagation) สำคัญกว่าพลังในการค้น ส่วน global constraint อย่าง single loop เป็นจุดอ่อนของ local search แต่จัดการได้ดีด้วย symbolic reasoning

---

## 7. แบ่งงาน

### แบบ 3 คน (คนละประมาณ 8 ชม. รวม 24 ชม.)

| | **คนที่ 1: Search & CSP** | **คนที่ 2: Solvers & Experiments** | **คนที่ 3: Data, Vision & Video** |
|---|---|---|---|
| งานหลัก | โครงสร้างข้อมูลกลาง (grid, edges, ตรวจคำตอบ) · DFS baseline · CSP + MRV + propagation | z3 + lazy loop elimination · Simulated Annealing · สคริปต์รันการทดลอง, เก็บผล, ทำกราฟ | ชุดโจทย์จาก Loopy + parser · visualizer และ animation · (stretch) CNN อ่านภาพ · ตัดต่อวิดีโอ |
| ชม. โดยประมาณ | 2 + 1.5 + 4.5 = **8** | 3 + 3 + 2 = **8** | 2 + 2 + 2 + 2 = **8** |
| ส่วนในวิดีโอ | อธิบายกติกา, formulation, DFS→CSP | z3, SA และผลการทดลอง | Neuro-symbolic demo + สรุป |

### แบบ 2 คน (คนละประมาณ 12 ชม.)

| | **คนที่ 1: Search & CSP + Data** | **คนที่ 2: z3 + Experiments + Video** |
|---|---|---|
| งาน | โครงสร้างข้อมูลกลาง · DFS · CSP + propagation · ชุดโจทย์ + parser · visualizer | z3 + lazy loop · SA (หรือ CNN เลือกอย่างใดอย่างหนึ่ง) · สคริปต์ทดลอง + กราฟ · ตัดต่อวิดีโอ |
| ชม. | **12** | **12** |

> แบบ 2 คนให้ตัด SA **หรือ** CNN ออกหนึ่งอย่าง ถ้าอยากเน้นหัวข้อ Neuro Symbolic ให้เก็บ CNN ไว้

### ลำดับงานและจุดที่ต้องรอกัน
```
[ทุกคน 30 นาที] ตกลง interface: รูปแบบไฟล์โจทย์ + โครงสร้าง edges + solve(clues)
        │
        ├──► คนที่ 1: data structure + checker ──► DFS ──► CSP
        ├──► คนที่ 2: z3 (ใช้ checker ของคนที่ 1) ──► SA
        └──► คนที่ 3: ชุดโจทย์ + visualizer ──► (CNN)
                                │
        [รวมงาน] คนที่ 2 รันการทดลองทุก solver บนชุดโจทย์ของคนที่ 3
                                │
        [ทุกคน] อัดส่วนของตัวเอง ──► คนที่ 3 ตัดต่อ ──► ส่ง MCV
```

---

## 8. โครงวิดีโอ 10 นาที

| เวลา | เนื้อหา |
|---|---|
| 0:00–1:00 | Hook: โชว์ puzzle ยาก แล้ว solver แก้เสร็จใน 1 วินาที · แนะนำกติกา |
| 1:00–2:30 | Problem formulation (variables, 3 constraints) และทำไมถึงเป็น NP-complete |
| 2:30–4:30 | DFS เทียบกับ CSP + propagation พร้อม animation และกราฟจำนวน node |
| 4:30–6:30 | z3 + lazy loop elimination โชว์ตอนได้หลายวงแล้วตัดทิ้งจนเหลือวงเดียว |
| 6:30–7:30 | Simulated Annealing: ทำไมถึงติดกับดักแบบหลายวง |
| 7:30–9:00 | Neuro-symbolic demo: ถ่ายรูปแล้วได้คำตอบ (หรือสรุปกราฟเปรียบเทียบรวม ถ้าไม่ได้ทำ) |
| 9:00–10:00 | สรุป: สิ่งที่ได้เรียนรู้ และข้อจำกัด |

---

## 9. ความเสี่ยงและทางรับมือ

| ความเสี่ยง | ทางรับมือ |
|---|---|
| CSP ทำนานเกินงบ 24 ชม. | เริ่มจาก forward checking ก่อน แล้วค่อยเพิ่มกฎ propagation ทีละข้อ (ได้กราฟ ablation เพิ่มด้วย) |
| SA ไม่เจอคำตอบเลยในตารางใหญ่ | ไม่ต้องกังวล ผลลบนี้เอาไปเล่าในวิดีโอได้ ทดลองแค่ 5×5 / 7×7 ก็พอ |
| CNN ไม่เสร็จ | เป็น stretch goal อยู่แล้ว ตัดออกได้ เพราะ z3 ครอบคลุม Neuro Symbolic ฝั่ง symbolic แล้ว |
| ไม่แน่ใจว่าหัวข้อตรงตามโจทย์ไหม | ถาม TA หรืออาจารย์ก่อนเริ่ม ว่า Slitherlink ที่ใช้หัวข้อ 4–6 + Neuro Symbolic ผ่านเกณฑ์หรือไม่ |
| ใช้เวลาเกิน 24 ชม. | จดชั่วโมงของแต่ละคนใน log ตลอด และตัด stretch goal ก่อน |

**ทำไมไม่ใช้หัวข้อ 7–9:** Ant Colony พอทำได้ เพราะคำตอบเป็นวงคล้าย TSP แต่ต้องฝืนมากและไม่มีงานอ้างอิงเลย PSO ออกแบบมาสำหรับค่าต่อเนื่อง และ Game Playing ต้องมีคู่แข่ง ควรพูดถึงสั้นๆ ในวิดีโอว่าพิจารณาแล้วแต่ไม่เหมาะเพราะอะไร

---

## 10. โครงสร้าง repo (เสนอ)

```
slitherlink/
├── puzzles/            # โจทย์ .txt แยกตามขนาด
├── core/
│   ├── grid.py         # Puzzle, edges, parser
│   └── checker.py      # ตรวจคำตอบ + find_loops
├── solvers/
│   ├── dfs.py
│   ├── csp.py
│   ├── z3_solver.py
│   └── sa.py
├── vision/             # (stretch) render ภาพ, CNN, ตัดตาราง
├── viz/                # วาดโจทย์และคำตอบ, animation
├── experiments/run.py  # รันทุก solver แล้วบันทึกเป็น CSV
└── results/            # CSV + กราฟ
```

---

## 11. แหล่งอ้างอิง

- Yato, T. (2000). *Complexity and Completeness of Finding Another Solution and its Application to Puzzles* (IPSJ): https://ipsj.ixsq.nii.ac.jp/records/32081/export/bibtex
- Demaine, E. *Playing Games with Algorithms: Algorithmic Combinatorial Game Theory*: https://arxiv.org/pdf/cs/0106019
- How to solve Slitherlink using SAT solver: https://esolangs.org/wiki/User:Hakerh400/How_to_solve_Slitherlink_using_SAT_solver
- Optilog – Solving the Slitherlink Problem (การตัดวงย่อย): https://ulog.udl.cat/static/doc/optilog/html/optilog/use-cases/slitherlink/solving-slitherlink.html
- TU Berlin BA thesis (2026) – CP-SAT vs deductive search: https://doc.neuro.tu-berlin.de/bachelor/2026-BA-OmarAlkhatib.pdf
- Radboud BA thesis (2021) – connectivity constraint ใน SMT: https://www.cs.ru.nl/bachelors-theses/2021/Gerhard_van_der_Knijff___1006946___Solving_and_generating_puzzles_with_a_connectivity_constraint.pdf
- grilops – Python/z3 สำหรับ grid puzzle: https://github.com/space-egret/grilops
- Constraint propagation สำหรับ Slitherlink: https://dev.to/sendotltd/solving-slitherlink-with-constraint-propagation-fixpoint-cluevertex-rules-closed-loop-pruning-500j
- Light Up: HC vs SA vs NN vs EA: https://arxiv.org/pdf/2107.10429v1.pdf
- Simon Tatham's Portable Puzzle Collection (Loopy): https://www.chiark.greenend.org.uk/~sgtatham/puzzles/
- Colab ของวิชา: z3-solver, Neuro Symbolic AI (ลิงก์อยู่ในหน้าเว็บวิชา หัวข้อ First Order Logic)
