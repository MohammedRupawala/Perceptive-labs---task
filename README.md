# PDF Invoice Parser

A FastAPI service that extracts structured data from PDF invoices. It supports two modes:

- **Local** — keyword/fuzzy extraction using `pdfplumber` (no API key needed)
- **AI** — structured extraction via the [Groq](https://groq.com) API

---

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (recommended) **or** pip

---

## Setup

### 1. Clone the repository

```bash
git clone <repo-url>
cd perceptive-labs-task
```

### 2. Create the environment file

Copy the example below and save it as `.env` in the project root:

```env
# .env

# Required for AI mode (use_ai=true)
GROQ_API_KEY=your_groq_api_key_here

# Optional overrides (defaults shown)
GROQ_API_BASE=https://api.groq.com/openai/v1
GROQ_DEFAULT_MODEL=openai/gpt-oss-120b
```

> Get a free API key at [console.groq.com](https://console.groq.com).  
> `GROQ_API_KEY` is only required when calling the endpoint with `use_ai=true`.

### 3. Install dependencies

**With uv (recommended):**

```bash
uv sync
```

**With pip:**

```bash
pip install -r requirements.txt
# or
pip install fastapi[standard] groq pdfplumber uvicorn python-dotenv
```

### 4. Run the server

**With uv:**

```bash
uv run uvicorn app.main:app --reload
```

**With uvicorn directly:**

```bash
uvicorn app.main:app --reload
```

The server starts at `http://localhost:8000`.

---

## API

### `GET /`

Health check.

**Response:**
```json
{ "status": "ok" }
```

---

### `POST /parse`

Parse a PDF invoice and return structured data.

**Form fields:**

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `input_pdf` | file | Yes | — | PDF file to parse |
| `use_ai` | bool | No | `false` | Use Groq AI for extraction |

#### Example — local extraction (no API key needed)

```bash
curl -X POST http://localhost:8000/parse \
  -H "accept: application/json" \
  -F "input_pdf=@invoice.pdf;type=application/pdf" \
  -F "use_ai=false"
```

#### Example — AI extraction

```bash
curl -X POST http://localhost:8000/parse \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "input_pdf=@sales_2946.pdf;type=application/pdf" \
  -F "use_ai=true"
```

#### Response body (`200 OK`)

```json
{
  "BillingParty": {
    "CompanyName": "HONESTFALCON RESOURCES PVT LTD (JAMNAGAR)",
    "ContactDetails": {
      "Phone": ["9138940796", "8059641111"],
      "Email": "honestfalconresources5@gmail.com",
      "Website": null
    },
    "Address": "R.S 78/3, Plot No.58,59,60,61, Khijadiya Highway, Opposite Suraj Cotton Mill, Jamnagar, Gujarat-361007"
  },
  "Recipient": {
    "Name": "SANMATI COAL & COKES PRIVATE LIMITED",
    "CustomerID": "24AAARCS6957L1ZG",
    "Address": "B 507, SYNERGY OPP COMMERCE HOUSE, NR VODAPHONE CORPORATE ROAD, PRAHLAD NAGAR, Ahmedabad, Gujarat-380015"
  },
  "BillSummary": {
    "InvoiceNumber": "2946",
    "IssueDate": "2025-06-05",
    "DueDate": null,
    "BillingPeriod": null
  },
  "ChargesBreakdown": {
    "LineItems": []
  }
}
```

| Field | Description |
|---|---|
| `client_name` | Name of the invoice recipient |
| `items` | List of line items (`name`, `price`, `quantity`, `gst`) |
| `total_gst` | Total GST amount |
| `used_ai` | Whether AI extraction was used |
| `source` | `"groq"` or `"pdfplumber"` |
| `message` | Human-readable status note |

#### Error responses

| Code | Reason |
|---|---|
| `400` | No file provided, or file is not a PDF |
| `422` | No text could be extracted and `use_ai=false` |

---

## Interactive docs

Once the server is running, open:

- **Swagger UI** → [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc** → [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## Project structure

```
perceptive-labs-task/
├── app/
│   ├── main.py          # FastAPI app and route definitions
│   ├── utils.py         # PDF extraction and Groq integration
│   ├── confif.py        # Environment variable loading
│   └── types/
│       └── types.py     # Pydantic request/response models
├── .env                 # Your local secrets (not committed)
├── pyproject.toml
└── README.md
```
