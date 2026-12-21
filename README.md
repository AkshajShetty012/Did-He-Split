# Did-He-Split

An AI-powered expense-sharing tool built for **Emerging Technologies: A Primer**.
It scans receipt photos using **Tesseract OCR**, extracts structured items/taxes/totals using an **LLM**, assigns items to group members from plain-English instructions, splits tax & service charge proportionally, and minimizes settlement transfers inside **Excel** (orchestrated with **UiPath Studio**).

## Quick Setup (for teammates)

1. **Install prerequisites:**
   - Python 3.10+ with packages:
     ```bash
     pip install pillow pytesseract openpyxl requests
     ```
   - [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (default Windows path: `C:\Program Files\Tesseract-OCR\tesseract.exe`)
   - *(Optional)* UiPath Studio to run `Main.xaml`.

2. **Add your API key (keep it private!):**
   - Copy `.env.example` to `.env` in the project root.
   - Add one key (no quotes needed), e.g.:
     ```env
     GROQ_API_KEY=your_groq_key_here
     ```
   - Also supports `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `OLLAMA_HOST=http://localhost:11434`.

3. **Run the pipeline:**
   ```bash
   # Create a fresh DidHeSplit.xlsx template with sample data
   python Code/main.py init

   # Scan a receipt image -> preprocess -> OCR -> LLM JSON -> 2_Items + 5_EvalLog
   python Code/main.py scan "receipts/garden_restaurant.jpg"

   # Assign items from 1_Setup text -> calculate balances & min transfers
   python Code/main.py settle

   # Or run scan + settle together
   python Code/main.py run "receipts/garden_restaurant.jpg"
   ```

4. **Track payments:**
   Open `DidHeSplit.xlsx` -> `4_Settlement`, change `No` to `Yes` when someone pays, save, and re-run:
   ```bash
   python Code/main.py settle
   ```

## Project Structure

- `Code/config.py` — paths, tolerance, currency, `.env` loader, LLM provider auto-detection
- `Code/preprocess.py` — grayscale, upscale, orientation check, median-filter denoise, contrast boost, Otsu threshold
- `Code/ocr_extract.py` — Tesseract OCR, LLM structured JSON parsing, regex fallback, sum validation (`OK` / `NEEDS REVIEW`)
- `Code/assign_and_settle.py` — natural-language item assignment, proportional tax/service charge, greedy min-transfers
- `Code/excel_io.py` — reads/writes `DidHeSplit.xlsx` (`1_Setup`, `2_Items`, `3_Balances`, `4_Settlement`, `5_EvalLog`)
- `Code/main.py` — CLI entry point (`init`, `scan`, `settle`, `run`)
- `receipts/` — receipt photos for testing/evaluation
- `Main.xaml`, `project.json` — UiPath Studio project files
- `.env.example` — template for API keys (`.env` is gitignored)

## Important Notes

- Never commit `.env` or real API keys.
- Only log real measured test results in `5_EvalLog` for evaluation.
