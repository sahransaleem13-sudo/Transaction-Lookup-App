# Transaction Lookup — Secure Local Precedent System

A secure, offline desktop web app designed specifically for Australian bookkeepers preparing Business Activity Statements (BAS). 

When you encounter an unfamiliar or cryptic bank narrative in a new client's file, simply paste it into the app. It searches the categorised history of all your past completed clients, computes a consensus, and gives you **ONE clear recommendation**:
1. **Suggested CATEGORY (Account Name)**
2. **Suggested GST / TAX CODE** (e.g. `GST on purchases`, `GST free`, `Out of Scope`)
3. Precedent statistics (e.g. `used by 5 of 6 clients | 83% confidence`)
4. Early alerts if past clients had **mixed tax treatments** (e.g. 3 clients GST vs 2 clients GST-free).

---

## ⚡ 1-Minute Quick Start

### Option A: Double-Click (Easiest)
Simply double-click the **`run.bat`** file located inside the project folder:
```
C:\Users\PC\.gemini\antigravity\scratch\bas_categoriser\run.bat
```
This automatically launches your local server and opens your browser at **`http://127.0.0.1:8501`**.

### Option B: PowerShell / Terminal Command
Open PowerShell, navigate to the folder, and run:
```powershell
cd C:\Users\PC\.gemini\antigravity\scratch\bas_categoriser
.\venv\Scripts\streamlit.exe run app.py --server.address=127.0.0.1 --server.port=8501
```

### Option C: Deploy to Streamlit Community Cloud (GitHub)
1. Push `app.py`, `requirements.txt`, `.gitignore`, `README.md`, `config/`, `core/`, `sample_data/`, and `.streamlit/config.toml` to a GitHub repository.
2. On [share.streamlit.io](https://share.streamlit.io), select your repository and set the **Main file path** to `app.py`.
3. Leave the **Secrets** box empty (no hardcoded API keys or passwords are used).
4. Note: Streamlit Community Cloud storage is ephemeral across restarts/redeploys—use **Settings & Security → Backup & Restore** (`.basbak`) to keep an encrypted copy of your precedent database.

---

## 📖 One-Page User Guide

### 1. First-Time Setup & Unlocking
1. On your very first run, set a **Master Password**. This password derives a 256-bit AES key used to encrypt your local precedents database.
2. Every time you open the app, enter this password to unlock your precedent library.
3. *Security Note:* Your password is kept strictly in volatile memory while the app runs and is never stored on disk. When you close the app or click **Lock Database**, the database remains encrypted at rest.

### 2. Importing Past Completed Clients
1. Go to the **`Import Client Files`** tab.
2. In QuickBooks Online, export your *"Transaction Detail by Tax Code"* (or *"Transaction detail by GST Code"*) as a **CSV** or **Excel (.xlsx)** file.
3. Drag-and-drop the file into the uploader.
4. Set an **Anonymised Client ID** (e.g. `Client_01`, `Client_02`).
   > **Important:** Never use real client names or business names as the Client ID.
5. Check or uncheck *"Drop amount column"* (keep checked if you prefer not to store dollar amounts).
6. Click **Confirm & Import**. The app:
   - Strips subtotal lines and blank rows.
   - Detects Tax Code banner rows (`BAS-W1`, `GST on purchases`, `GST free`, `Out of Scope`) and links each child transaction to its correct tax code.
   - Saves the precedents into your encrypted database and updates the search engine immediately!

### 3. Categorising an Unfamiliar Transaction
1. Go to the **`Categorise Transactions`** tab.
2. Paste the bank description (e.g. `PRECISION SUPER 513418` or `SPLOSE PTY LTD ADELAIDE`).
3. View the **Recommended Treatment Box**:
   - Primary Suggestion: Category + Tax Code.
   - Precedent Ratio: How many distinct clients used this treatment.
   - Confidence percentage.
   - Top 2 alternatives (if any other treatment was used).
4. Click the one-click copy box to copy `"Category | Tax Code"`.
5. Check the **Evidence Table** below to see the exact past client transactions backing up the suggestion.

### 4. Mixed Treatment Warning
If past clients handled this supplier differently (e.g. 3 clients claimed `GST on purchases` while 2 treated it as `GST free purchases`), an **Amber Warning Box** appears:
> ⚠️ **Mixed Tax Treatment Alert:** 3 clients 'GST on purchases', 2 clients 'GST free purchases'. Check supplier invoice or GST registration.

### 5. Curating Precedents (Reinforce or Exclude)
In the Evidence Table:
- Mark a precedent as **⭐ Confirmed Correct** to boost its weighting by +20% in future queries.
- Mark an unusual row as **🚫 Do Not Use** to exclude it from all future search results.

### 6. Batch Mode
Need to categorise 30 transactions at once?
1. Under **`Categorise Transactions`**, switch to the **Batch Processing** tab.
2. Paste a list of descriptions (one per line) or upload a CSV.
3. Click **Process Batch Suggestions**.
4. Download the resulting spreadsheet containing all suggested Categories and GST codes with a single click.

### 7. Managing Clients & Backups
- **`Client Library`**: Rename Client IDs, re-import updated reports, or delete a client.
- **`Settings & Security`**:
  - Add or remove noise words (e.g. `direct debit`, `commbiz`, `eftpos`).
  - Generate an encrypted backup file (`.basbak`) to keep on a USB drive.
  - Restore a backup whenever needed.
  - "Nuclear Erase" button to wipe all data cleanly if required.

---

## 🛡️ Security & Zero-Cloud Verification Checklist

You can independently verify that **zero data leaves your computer**:

| # | Verification Check | How to Verify on Windows |
|---|---|---|
| **1** | **Offline Operation** | Disconnect your Wi-Fi or unplug your ethernet cable. The app will continue running and categorising with 100% functionality. |
| **2** | **Strict Localhost Binding** | Open PowerShell and run: `netstat -ano \| findstr 8501`. You will see it listening strictly on `127.0.0.1:8501` (loopback only), never on `0.0.0.0` or public IP addresses. |
| **3** | **Zero Telemetry** | Streamlit telemetry is permanently disabled in `.streamlit/config.toml` (`gatherUsageStats = false`). |
| **4** | **No AI / Cloud APIs** | All matching uses standard deterministic Python math libraries (`rapidfuzz`, `scikit-learn` TF-IDF, token overlap). No OpenAI, Claude, Gemini, or external API calls are made at runtime. |
| **5** | **AES-256-GCM at Rest** | Open the database file at `data/precedents.db.enc` in Notepad. It is 100% encrypted binary ciphertext — no payee names, bank text, or numbers are readable. |
| **6** | **Formula Injection Defense** | All imported text starting with Excel formula characters (`=`, `@`, `+`, `-`) is automatically escaped to prevent DDE/formula attacks when exporting to spreadsheets. |

---

## 🧪 Automated Test Suite

To verify the parser, normaliser, encryption, and matching engine at any time, run:
```powershell
.\venv\Scripts\pytest.exe --rootdir . tests/ -v
```
All 9 automated unit and end-to-end test suites verify:
- Accurate tax code inheritance from QBO exports.
- Matching "PRECISION SUPER" to "Precision Super Services" yielding "Superannuation Payable" and the correct tax code.
- Automatic detection of mixed tax treatments across clients.
- Clean rejection of weak/unrelated matches ("No reliable precedent").
- Complete encryption, password protection, and backup/restore round-trip.
