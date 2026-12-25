# context-mcp — Albert, Local Coding Assistant with Safe File Access

MCP (Model Context Protocol) server + client chat lokal untuk asisten coding bernama **Albert**.
Project ini menggabungkan empat komponen: server MCP dengan alat baca/tulis file yang aman,
client chat yang terhubung ke model lokal via Ollama, sistem memori otomatis dua tingkat
(short-term dan long-term), serta lapisan keamanan file berbasis aturan blokir.

Semua komponen berjalan lokal: tidak ada data yang keluar dari mesin, model LLM diambil dari
Ollama, dan setiap akses file divalidasi oleh lapisan kebijakan sebelum menyentuh disk.

## Highlight Portofolio

Project ini menunjukkan kemampuan yang relevan untuk pekerjaan backend / AI engineering:

| Aspek | Yang dikerjakan di project ini |
|---|---|
| Integrasi LLM tool-calling | Loop `tool_calls` format OpenAI yang dieksekusi terhadap server MCP via stdio |
| Arsitektur client–server | Protokol MCP (JSON-RPC over stdio) dengan lifecycle `initialize` → `list_tools` → `call_tool` |
| Security by design | Lapisan kebijakan file: root allowlist, path traversal check, blocklist file/ekstensi/direktori |
| Prompt-layer defense | Aturan keamanan di-inject ke docstring tool sehingga model membacanya sebagai konteks |
| Memory management | Short-term window (JSON) + long-term ringkasan (SQLite) untuk model berjendela konteks kecil |
| Packaging Python modern | `uv`, `pyproject.toml`, entry-point scripts, Python 3.14 |

## Design System

Bagian ini mendokumentasikan "design system" internal project: prinsip, pola, dan konvensi
yang dipakai semua modul. Setiap kode baru di repo ini diharapkan mengikuti aturan di bawah.

### Prinsip desain

1. **Security-first, deny by default.** Semua akses file harus melewati `blocked_rules.py`
   sebelum operasi I/O. Jika sebuah path tidak terbukti aman, akses ditolak, bukan diperbolehkan.
2. **Satu sumber kebenaran untuk kebijakan.** Aturan blokir hanya didefinisikan di
   `blocked_rules.py` (`BLOCKED_FILES`, `BLOCKED_EXTENSIONS`, `BLOCKED_DIRS`, `ALLOWED_ROOTS`).
   Modul tool tidak boleh mendefinisikan aturannya sendiri.
3. **Pertahanan berlapis.** Validasi dilakukan dua kali dengan mekanisme berbeda:
   pengecekan path di kode (keras, tidak bisa dilewati model) dan instruksi aturan di
   docstring tool (lunak, dibaca model sebagai konteks). Kegagalan satu lapis tidak
   membuka celah di lapis lain.
4. **Memori otomatis, bukan opt-in.** Client memanggil `AutoMemoryManager` sebelum dan
   sesudah setiap giliran. Model tidak perlu (dan tidak bisa) memanggil tool memori.
5. **Konfigurasi lewat environment variable dengan default yang aman.** Tidak ada secret di
   kode; endpoint dan model bisa diganti tanpa mengubah source (`OLLAMA_BASE_URL`,
   `OLLAMA_MODEL`, `ALLOWED_ROOTS`).
6. **Tool tidak melempar exception ke model.** Setiap kegagalan dikembalikan sebagai string
   yang bisa dibaca model, supaya loop tool-calling tetap sehat saat terjadi error.

### Pola arsitektur

```
Transport        Tool layer              Policy layer              Storage
─────────        ────────────            ─────────────             ────────
stdio JSON-RPC → server.py (registry) → blocked_rules.py        → filesystem
                 tools/read_context.py     resolve_target()
                 tools/write_context.py    is_allowed() + blocklist
                 utils/manager.py        → parent_memory/ (JSON + SQLite)
```

- **Registry tool.** `server.py` hanya mendaftarkan modul; setiap file di `tools/`
  mengekspor satu fungsi `<nama>_tools(mcp)` yang memasang tool miliknya lewat decorator
  `@mcp.tool()`. Menambah tool baru = menambah satu file di `tools/` + satu baris registrasi
  di `server.py`. Tidak ada logika tool yang ditulis langsung di `server.py`.
- **Policy module terpisah.** `blocked_rules.py` meng-export konstanta aturan dan dua helper
  murni (`resolve_target`, `is_allowed`). Modul ini sendiri masuk `BLOCKED_FILES` sehingga
  AI tidak bisa mengubah aturan mainnya sendiri.
- **Manager class untuk state.** `AutoMemoryManager` (`utils/manager.py`) adalah satu-satunya
  pemilik state percakapan: schema SQLite, window short-term, dan penyusunan pesan untuk LLM.
  Client hanya memanggil dua metode publiknya: `build_messages_for_llm()` dan `save_turn()`.
- **Injection point untuk summarizer.** `save_turn()` menerima `summarizer_fn` opsional;
   default memotong 500 karakter. Ringkasan yang lebih cerdas bisa dipasang tanpa mengubah
   client.
- **Client sebagai orchestrator.** `client.py` bertanggung jawab atas urutan hidup sesi:
   spawn server (`uv run --project <root> context-mcp`), `initialize`, `list_tools`,
   konversi skema tool MCP → format fungsi OpenAI, loop `tool_calls`, dan persistensi memori.
   Server tidak tahu apa pun tentang LLM; client tidak tahu apa pun tentang aturan file.

### Konvensi kode dan penamaan

| Konvensi | Ketentuan |
|---|---|
| Struktur paket | `src/context_mcp/` layout; subfolder `tools/` (tool MCP), `utils/` (state & helper) |
| Penamaan file tool | `<verb>_context.py` untuk tool yang menyentuh context project (`read_context`, `write_context`) |
| Penamaan entry point | `context-mcp` (server), `context-mcp-chat` (client), dideklarasikan di `[project.scripts]` |
| Penamaan tool & resource | snake_case, kata kerja di depan (`read_context`, `write_context`, `add`); resource pakai skema URI (`greeting://{name}`) |
| Docstring tool | Ditulis untuk dua pembaca sekaligus: manusia dan model. Aturan keamanan untuk model di-inject dinamis dari konstanta `blocked_rules.py`, bukan diketik manual |
| Error handling | `try/except` di tepi I/O, return string `"Access denied: ..."` / `"error: ..."`; tidak ada traceback yang bocor ke loop chat |
| Konfigurasi | `os.environ.get(NAMA, default)` di titik masuk modul; default selalu localhost/aman |
| Penyimpanan state runtime | Hanya di `parent_memory/` (direktori ini juga diblokir dari akses tool) |
| Artefak mati | File lama yang tidak dipakai kode (mis. `src/memory.json`) tidak dihapus dari repo tapi diberi catatan di README |

### Konvensi keamanan (inti design system ini)

Aturan berlaku sama untuk semua tool file, saat ini dan yang akan datang:

1. **Batas root.** Path relatif di-anchor ke root project; path absolut hanya boleh di dalam
   root project atau direktori tambahan dari `ALLOWED_ROOTS` (dipisah `:`). Path traversal
   keluar root ditolak oleh `is_allowed()`.
2. **Self-protection.** `server.py` dan `blocked_rules.py` berada di `BLOCKED_FILES`, jadi
   AI tidak bisa menonaktifkan aturan blokirnya sendiri lewat tool tulis.
3. **Blocklist file sensitif.** `.env*`, kunci SSH privat (`id_rsa`, `id_ed25519`, dst.),
   `known_host`, `authorized_keys`.
4. **Blocklist ekstensi.** `.pem`, `.key`, `.ppk`, `.pub`.
5. **Blocklist direktori.** `.git`, `.ssh`, `.venv`, `__pycache__`, `parent_memory`.
6. **Refusal tanpa kebocoran.** Jika user meminta mengakses target terblokir, model diminta
   menolak tanpa mengutip isi atau detail aturannya (instruksi ini ada di docstring
   `write_context`).

## Arsitektur

```mermaid
flowchart TB
    subgraph CLIENT["Client (context-mcp-chat)"]
        UI["Terminal chat loop<br/>(input user / cetak balasan)"]
        MEM["AutoMemoryManager"]
        ST["short_term.json<br/>(riwayat 2 pesan terakhir)"]
        LT["long_term.db<br/>(SQLite, ringkasan percakapan)"]
        LLM["AsyncOpenAI client<br/>→ Ollama /v1"]
        UI --> MEM
        MEM --> ST
        MEM --> LT
        MEM --> LLM
    end

    subgraph SERVER["MCP Server 'albert' (context-mcp)"]
        TOOLS["Tools MCP"]
        RC["read_context"]
        WC["write_context"]
        ADD["add / greeting<br/>(tool &amp; resource demo)"]
        RULES["blocked_rules.py<br/>lapisan keamanan file"]
        TOOLS --> RC
        TOOLS --> WC
        TOOLS --> ADD
        RC --> RULES
        WC --> RULES
        RULES --> FS[("Filesystem<br/>(project root + ALLOWED_ROOTS)")]
    end

    UI -- "spawn via uv run<br/>stdio (JSON-RPC)" --> SERVER
    LLM -- "HTTP: chat.completions<br/>+ tool_calls" --> OLLAMA["Ollama<br/>(qwen2.5:1.5b)"]
    OLLAMA -- "tool_calls" --> LLM
    LLM -- "session.call_tool()" --> TOOLS
    TOOLS -- "hasil teks" --> LLM
```

Versi ASCII sederhana:

```
+---------------------------+        stdio (JSON-RPC)        +--------------------------+
|  CLIENT (client.py)      |  uv run --project <root> ...   |  MCP SERVER 'albert'     |
|                           | ------------------------------>|  (server.py)            |
|  AutoMemoryManager        |                                |                          |
|   |- short_term.json      |   session.call_tool(...)        |  read_context  ──┐       |
|   |- long_term.db (SQL)   | <------------------------------>|  write_context ──┼─> blocked_rules.py
|                           |        hasil tool (teks)       |  add, greeting  ──┘       |
|  AsyncOpenAI ─────────────|──HTTP /v1──>  Ollama (qwen2.5:1.5b)                    |
+---------------------------+                                +--------------------------+
```

## Penjelasan Komponen

### 1. Client (`src/context_mcp/client.py`)

Titik masuk `context-mcp-chat`. Menggunakan `AsyncOpenAI` yang diarahkan ke endpoint
OpenAI-compatible milik Ollama (default `http://localhost:11434/v1`, model `qwen2.5:1.5b`).
Alur satu sesi chat:

1. Menjalankan server MCP sebagai subprocess lewat `uv run --project <root> context-mcp`
   dan terhubung melalui transport **stdio**.
2. Memanggil `session.initialize()` lalu `session.list_tools()` untuk mengambil daftar tool
   dari server, lalu mengubahnya menjadi skema fungsi format OpenAI (`openai_tools`).
3. Untuk setiap input user:
   - `AutoMemoryManager.build_messages_for_llm()` menyusun daftar pesan: system prompt +
     ringkasan long-term + riwayat short-term + input user.
   - Pesan dikirim ke model. Jika model membalas dengan `tool_calls`, client mengeksekusi
     setiap tool lewat `session.call_tool()`, menambahkan hasilnya sebagai pesan role `tool`,
     lalu memanggil model lagi. Loop ini berulang sampai model berhenti memanggil tool
     dan menghasilkan jawaban final. Argumen tool yang bukan JSON valid dilewati dengan
     pesan diagnostik, bukan crash.
   - `AutoMemoryManager.save_turn()` menyimpan pasangan tanya-jawab ke memori secara otomatis,
     tanpa perlu model memanggil tool memori.

### 2. Server MCP (`src/context_mcp/server.py`)

Server bernama `albert`, titik masuk `context-mcp`. Bertindak sebagai registry tool saja:

- `read_context(file_path)` — baca file teks di dalam project sebagai context.
- `write_context(file_path, content)` — tulis/buat file di dalam project. Docstring tool ini
  sengaja di-inject dengan aturan keamanan sehingga model membacanya sebagai bagian dari
  deskripsi tool.
- `add(a, b)` dan resource `greeting://{name}` — contoh tool/resource tambahan.

### 3. Lapisan keamanan (`src/context_mcp/blocked_rules.py`)

Modul kebijakan tunggal (lihat bagian Design System). Semua tool file memanggil helper yang
sama (`resolve_target` + `is_allowed` + pengecekan blocklist) sebelum menyentuh disk.

### 4. Memori otomatis (`src/context_mcp/utils/manager.py`)

`AutoMemoryManager` (dipakai client, bukan tool MCP) menyimpan state di `parent_memory/`:

- **Short-term** — `short_term.json`: riwayat pesan mentah (window diatur lewat
  `max_short_term`). Disisipkan utuh ke prompt setiap giliran.
- **Long-term** — `long_term.db` (SQLite, tabel `summaries`): saat riwayat melebihi batas,
  pesan-pesan lama dipadatkan menjadi satu ringkasan (default: potongan 500 karakter,
  atau fungsi summarizer eksternal bila diberikan lewat `summarizer_fn`) dan disimpan ke
  SQLite. Tiga ringkasan terakhir disisipkan ke system prompt sebagai
  `[Previous Conversation Summaries]`.

Efeknya: konteks yang dikirim ke model lokal (yang berjendela konteks kecil) tetap ringkas,
sementara riwayat lebih panjang tetap tersedia.

## Struktur Direktori

```
projects_1/
├── pyproject.toml            # metadata, dependency (mcp, httpx), entry points
├── README.md
├── parent_memory/            # state memori (dibuat otomatis saat chat berjalan)
│   ├── short_term.json       # riwayat pesan terbaru
│   └── long_term.db          # SQLite ringkasan percakapan lama
├── skill/                    # (kosong, disiapkan untuk skill tambahan)
└── src/
    ├── memory.json           # artefak lama, tidak dipakai oleh kode
    └── context_mcp/
        ├── __init__.py
        ├── server.py         # registry tool: server 'albert' + registrasi modul tools
        ├── client.py         # chat client: Ollama + loop tool-call + memori
        ├── blocked_rules.py  # modul kebijakan: allowlist root + blocklist file
        ├── tools/
        │   ├── read_context.py
        │   ├── write_context.py
        │   └── memory_context.py   # (placeholder, belum berisi tool)
        └── utils/
            ├── manager.py    # AutoMemoryManager (short/long term)
            └── __init__.py
```

## Menjalankan

Prasyarat: Ollama berjalan lokal dengan model `qwen2.5:1.5b` (atau set `OLLAMA_MODEL`).

```bash
# Server MCP saja
uv run context-mcp

# Chat client (otomatis men-spawn server sebagai subprocess)
uv run context-mcp-chat
```

Environment variable opsional:

| Variabel         | Default                        | Fungsi                                    |
|------------------|--------------------------------|-------------------------------------------|
| `OLLAMA_BASE_URL`| `http://localhost:11434/v1`    | Endpoint OpenAI-compatible Ollama         |
| `OLLAMA_MODEL`   | `qwen2.5:1.5b`                 | Model yang dipakai client                 |
| `ALLOWED_ROOTS`  | (kosong)                       | Root tambahan di luar project, dipisah `:`|

## Alur Satu Giliran Chat

1. User mengetik input di terminal.
2. Client menyusun pesan: system prompt + ringkasan long-term + short-term + input user.
3. Pesan dikirim ke Ollama.
4. Bila model meminta tool (`read_context`/`write_context`), client meneruskannya ke server
   MCP lewat stdio; server memvalidasi path terhadap `blocked_rules.py` baru membaca/menulis
   file. Hasil dikembalikan sebagai teks ke model.
5. Model menghasilkan jawaban final; client mencetaknya dan menyimpan giliran ini ke
   `short_term.json` (dan memadatkan ke `long_term.db` bila melebihi batas).
