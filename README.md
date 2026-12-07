# LandChain AI — Local academic prototype

A runnable local prototype inspired by the uploaded research paper, **Enhanced Blockchain-Based Land Registration System with Integrated IPFS, Smart Contracts, and AI-Driven Fraud Detection**.

## Included pages
1. Application home page and dashboard
2. User registration and login
3. Land registration
4. Document upload and SHA-256 integrity fingerprint
5. Blockchain-style transaction details and hash-chain verification
6. Isolation Forest AI fraud/anomaly screening
7. Interactive property map (OpenStreetMap / Leaflet)
8. Ownership transfer request and administrator approval
9. QR code generation and local record verification

## Requirements
- Python 3.10 or newer
- Internet connection for installing Python packages and loading Bootstrap/Leaflet map assets from CDNs

## Run on Windows
1. Extract the ZIP.
2. Open Command Prompt in the extracted `land_registry_ai_blockchain` folder.
3. Run:

```bat
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py app.py
```

Open **http://127.0.0.1:5000** in your browser.

## Run on macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**.

## Demo administrator
- Email: `admin@landchain.local`
- Password: `Admin123!`

Create a normal account through the registration page to test the owner workflow. As admin, approve ownership transfer requests.

## Important implementation notes
This project is deliberately configured to run locally without API keys or blockchain wallets:
- **Ledger:** Uses a local SHA-256 hash-linked ledger in SQLite. It is tamper-evident for demonstration, but it is NOT an Ethereum transaction and does not create a public-chain transaction hash.
- **Document storage:** Files are saved in the local `uploads/` directory. The app creates a SHA-256 fingerprint and a `local-...` content reference. It is NOT an IPFS CID.
- **Fraud detection:** Uses scikit-learn Isolation Forest and a synthetic baseline plus locally entered records. It is a demonstration anomaly detector, not a validated legal fraud classifier and not trained on the paper's original dataset.
- **Map:** Uses OpenStreetMap tiles via Leaflet. Internet is needed for map tiles.
- **QR:** QR code opens the local app's verification route. It is only reachable from the same machine unless the app is hosted on a network.
- **Legal status:** This is an educational prototype, not an official government land registry, title verification service, or legal instrument.

## Data and reset
All users, lands, transactions and transfer requests you enter are saved permanently and shown again every time you start the app.
A plain-SQL backup, `data/seed_data.sql`, is refreshed on every startup and after every form submission. If `data/land_registry.db` is missing (for example after copying the project to another computer), the app rebuilds it from this file automatically and recreates missing QR codes. Keep `data/seed_data.sql` with the project.

SQLite data is stored in `data/land_registry.db`; uploaded documents are in `uploads/`; QR images are in `static/qr/`.
Stop the server and delete those generated contents (including `data/seed_data.sql`) if you want a clean demo. The demo administrator is recreated on next startup.

## Production upgrade path
To match the paper's deployment architecture, implement and configure:
1. A Solidity contract deployed to Ethereum Sepolia; connect with Web3.py and a wallet/RPC provider.
2. IPFS pinning/storage provider credentials and real CID handling.
3. A properly collected, labeled and independently evaluated land-transaction dataset.
4. Strong identity/KYC, authorization, audit logging, HTTPS, CSRF protection, backups and legal review.
5. A controlled administrative workflow integrated with the relevant land authority.
