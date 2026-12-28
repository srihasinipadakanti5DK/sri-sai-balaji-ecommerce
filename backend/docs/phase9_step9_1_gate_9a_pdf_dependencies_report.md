# Phase 9, Step 9.1 — Gate 9A: Native Multilingual PDF Dependencies & Font Integration Report

**Project:** Sri Sai Balaji Kirana and General Stores (`ShopEase`)  
**Date:** `2026-12-28`  
**Status:** **VERIFIED COMPLETE**

## 1. Approved & Installed Dependencies
- **Direct Dependencies Added (`backend/requirements.txt`):**
  - `fpdf2==2.9.0` (`LGPL-3.0-only`, pure-Python wheel, Python 3.14 + Windows + Linux compatible)
  - `uharfbuzz==0.57.0` (`Apache-2.0`, HarfBuzz complex-script shaping, `cp311-abi3-win_amd64` + Linux manylinux wheels)
- **Resolved Transitive Dependencies:**
  - `fonttools==4.69.1` (`MIT`)
  - `Pillow==13.0.0` (`MIT-CMU`)
- **Pre-Install Conflict Check:** `pip show fpdf` confirmed legacy `fpdf` was not installed.
- **Post-Install Consistency:** `pip check` returned `No broken requirements found.` (`exit code 0`).

## 2. Bundled Licensed Fonts (`backend/assets/fonts/`)
- **Source:** Official Noto Fonts GitHub (`https://github.com/notofonts/notofonts.github.io`), **SIL Open Font License 1.1** (`backend/assets/fonts/OFL.txt`, `11,357` B, SHA-256 `C71D239DF91726FC519C6EB72D318EC65820627232B2F796219E87DCF35D0AB4`).
- **Static TTF Files:**
  - `NotoSansTelugu-Regular.ttf` (`235,176` B, SHA-256 `B274780B69D1D23FE84B55E809A152CB2AC5306D33864B1F87622F6971871AAE`)
  - `NotoSansTelugu-Bold.ttf` (`243,412` B, SHA-256 `EC98C4F82ABFE52EBE00BE298D39C469DEB86CF027929987759BA1EAB361FBB4`)
  - `NotoSans-Regular.ttf` (`621,572` B, SHA-256 `478C558EA716033CD60C03438F628DFA75694DCF6B5F6D505A2F05FD2B4F3823`)
  - `NotoSans-Bold.ttf` (`631,484` B, SHA-256 `1DF075A380FC7CB898ACF64C1F7B3B4DD780DE3CAA860178BF929DE35817A913`)
- Proprietary Windows `Nirmala.ttc` was **not** redistributed.

## 3. HarfBuzz Shaping & PDF Verification
- Upgraded `backend/pdf_generator.py` to `fpdf2` + `set_text_shaping(use_shaping_engine=True)` + `set_fallback_fonts(["NotoSansTelugu"], exact_match=True)`.
- Verified synthetic English PDF (`28,816` B) and 35-item multi-page mixed Telugu/English/₹ PDF (`47,114` B, `NotoSansTelugu` embedded).
- Existing `tests.test_step6_17_invoices_receipts` executed against isolated temp SQLite DB.
