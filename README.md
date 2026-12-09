# SoftTrick (MacroDot) • v1.1.0

โปรแกรมควบคุมและชดเชยแรงดึงเมาส์ (Mouse Pull / Recoil Control Utility) บน Windows พัฒนาด้วย Python (Win32 API) และ Modern HTML/CSS/JS UI โดยเปิดใช้งานได้ทันทีแบบไม่ต้องผ่านหน้า Login

---

## สิ่งที่พัฒนาเสร็จเรียบร้อยแล้ว (What Has Been Built)

### 1. หน้าติดต่อผู้ใช้ (Modern Dark UI — `ui.html`)
- **Header & Status Bar:** แสดงชื่อโปรแกรม `SoftTrick • v1.1.0`, สถานะการทำงาน (`SYSTEM READY` / `SYSTEM ACTIVE` พร้อมไฟสถานะสีเขียว) และปุ่มสลับภาษา **THA / ENG** แบบเรียลไทม์
- **Navigation Sidebar:**
  - **ควบคุมรีคอยส์ (Recoil Control):** หน้าหลักสำหรับตั้งค่าการดึงเมาส์
  - **ตั้งค่าระบบ (System Settings):** ตั้งค่าโหมดคลิกขวาเล็ง (ADS Mode) และเปิด/ปิดเสียงสัญญาณแจ้งเตือน
  - **คู่มือการใช้งาน (User Guide):** อธิบายขั้นตอนการใช้งานและปุ่มลัด
- **ตัวปรับจูนแรงดึงและจังหวะ (Fine-Tune Sliders):**
  - `Horizontal X` (-50 ถึง +50 px): ปรับแรงดึงเมาส์แนวนอน (ซ้าย/ขวา)
  - `Vertical Y` (0 ถึง 150 px): ปรับแรงดึงเมาส์แนวตั้ง (ดึงลงเพื่อกันเมาส์ดีดขึ้น)
  - `Tick Rate` (1 ถึง 50 ms): ปรับความถี่ในการส่งคำสั่งดึงเมาส์
- **Interactive Radar (2D Pad):**
  - วงกลมเรดาร์ด้านขวาสามารถคลิกลากจุดสีขาวเพื่อปรับค่าแกน `X` และ `Y` ได้ทันที โดยซิงก์กับแถบสไลเดอร์แบบ 2 ทิศทาง
- **ระบบสล็อตบันทึกค่า (8 Preset Slots — `X1` ถึง `X8`):**
  - ตั้งชื่อสล็อตและบันทึกค่าแยกกันได้ 8 โปรไฟล์
  - รองรับการ **Import / Export** การตั้งค่าทั้งหมดเป็นไฟล์ `.json`

### 2. ระบบประมวลผลเบื้องหลัง (Win32 Backend Engine — `app.py`)
- **Win32 `SendInput` & `mouse_event`:** ส่งคำสั่งดึงเมาส์แบบ Relative Movement พร้อมระบบสะสมค่าทศนิยม (Sub-pixel Accumulator) ช่วยให้การดึงเมาส์สมูทในทุกความถี่ `Tick Rate`
- **2 โหมดการคลิก:**
  - **โหมดคลิกซ้ายดึงทันที:** กดคลิกซ้ายค้างเพื่อดึงเมาส์ลงทันที
  - **โหมดคลิกขวา + คลิกซ้าย (ADS Mode):** ดึงเมาส์ลงเฉพาะเมื่อกดคลิกขวาค้างพร้อมคลิกซ้าย
- **ระบบป้องกันการดึงเมาส์กวนหน้าต่างโปรแกรม (`is_maddox_ui_focused`):** ตรวจสอบชื่อหน้าต่างที่โฟกัสอยู่ (`GetForegroundWindow`) เพื่อไม่ให้เมาส์ไหลลงขณะกำลังคลิกปรับสไลเดอร์ในโปรแกรม `SoftTrick`
- **Global Hotkeys (ทำงานได้แม้พับหน้าจอ):**
  - ปุ่ม `Home` (หรือเปลี่ยนเป็นปุ่มอื่นได้จากหน้า UI): เปิด/ปิดระบบดึงเมาส์ พร้อมเสียงสัญญาณแจ้งเตือน (`winsound.Beep`)
  - ปุ่ม `F1` – `F8`: สลับสล็อตโปรไฟล์ `X1` – `X8` ได้ทันที
- **Single-Instance & Auto-Save:** บันทึกค่าลงไฟล์ `maddox_config.json` อัตโนมัติ และเปิดหน้าต่างโปรแกรมในโหมด App Window (`--app`)

### 3. ตัวเปิดโปรแกรมแบบ Standalone (`Launcher.cs` & `SoftTrick.exe`)
- คอมไพล์ด้วย C# (.NET Framework `csc.exe`) เป็นไฟล์ `SoftTrick.exe` สำหรับดับเบิลคลิกเปิดโปรแกรมโดยไม่มีหน้าต่าง Console สีดำ

---

## โครงสร้างไฟล์ในโปรเจกต์

| ไฟล์ | รายละเอียด |
|---|---|
| `app.py` | ระบบหลังบ้าน (Python Win32 Macro Engine + Local HTTP API Server พอร์ต `18765`) |
| `ui.html` | หน้าตาโปรแกรม (Frontend UI, Interactive Radar, Sliders, ภาษา THA/ENG) |
| `Launcher.cs` | ซอร์สโค้ด C# สำหรับสร้างไฟล์ `.exe` เปิดโปรแกรมแบบซ่อนหน้าต่าง Console |
| `SoftTrick.exe` | ไฟล์ Executable สำหรับดับเบิลคลิกเปิดใช้งานโปรแกรม |
| `maddox_config.json` | ไฟล์เก็บข้อมูลการตั้งค่าและโปรไฟล์ทั้ง 8 สล็อต |

---

## วิธีรันและพัฒนาต่อ (How to Run & Develop)

1. **เปิดใช้งานผ่านไฟล์ `.exe`:**
   - ดับเบิลคลิกที่ไฟล์ `SoftTrick.exe`
2. **รันผ่าน Python โดยตรง (สำหรับนักพัฒนา):**
   ```powershell
   py app.py
   ```
3. **คอมไพล์ `SoftTrick.exe` ใหม่เมื่อแก้ไข `Launcher.cs`:**
   ```powershell
   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:winexe /out:SoftTrick.exe Launcher.cs
   ```
