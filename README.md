# 📁 File Management Service 🚀

[🇮🇷 نسخه فارسی](README.fa.md)

A production-oriented file management backend service built with **FastAPI**, designed to provide secure file storage, management, and version control.

It focuses on reliable file operations, version history, file restoration, object storage, background processing, and scalable backend architecture.

## 📌 Overview

File Management Service provides a centralized solution for managing files through a RESTful API.

Users can upload, download, and manage their files while keeping track of previous versions. The service also supports comparing file versions and restoring older versions when needed.

Files are stored using **MinIO**, while PostgreSQL manages file metadata and version history. Redis and Celery support background processing and request rate limiting.

## 💡 Scenario

Imagine a platform where users frequently update documents, reports, or other files.

Instead of replacing existing files permanently, the system maintains their version history. Users can access previous versions, compare changes, and restore an older version whenever necessary.

This provides better file control, reduces the risk of accidental data loss, and makes file management more reliable.

## ✨ Features

- 🔐 **User Authentication:** Secure authentication and user management.
- 📤 **File Management:** Upload, download, and delete files.
- 🕓 **File Versioning:** Automatically maintain file version history.
- 🔍 **Version Comparison:** Compare different versions of a file.
- ♻️ **Version Restoration:** Restore a previous version when needed.
- ☁️ **Object Storage:** Store files using MinIO.
- ⚙️ **Background Processing:** Handle asynchronous tasks using Celery.
- 🚦 **Rate Limiting:** Protect API endpoints using Redis.
- 🗄️ **Database Management:** Store file metadata and version information using PostgreSQL.
- 🧪 **Automated Testing:** Test application functionality using Pytest.
- 🐳 **Containerization:** Run application services using Docker Compose.

## 🏗️ Architecture

The application follows a modular architecture with separate components for API routing, business logic, database operations, file storage, and background tasks.

### Architecture Overview

```text
                 Client
                   |
                   v
                Nginx
                   |
                   v
              FastAPI App
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
   PostgreSQL    Redis       MinIO
       |           |
       |           v
       |         Celery
       |           |
       |           v
       |       Background
       |         Tasks
       |
       v
  File Metadata
  & Version History
```

### 🛠️ Technology Stack

- **Backend:** Python 3.13, FastAPI
- **Database:** PostgreSQL 17, SQLAlchemy 2.0
- **Object Storage:** MinIO
- **Caching & Rate Limiting:** Redis 8
- **Background Tasks:** Celery
- **API Gateway / Reverse Proxy:** Nginx
- **Database Migrations:** Alembic
- **Testing:** Pytest, HTTPX
- **Containerization:** Docker, Docker Compose
- **CI/CD:** GitHub Actions, GitHub Container Registry

## 🕓 File Versioning

File versioning is one of the core features of this service.

Whenever a file is updated, the system preserves its previous version instead of permanently overwriting it.

Users can:

- View the version history of a file.
- Download a specific version.
- Compare two versions.
- Restore an older version.

This approach provides a safer and more flexible way to manage frequently updated files.

## ☁️ Storage & Background Processing

**MinIO** is used as the object storage layer, keeping file contents separate from relational database records.

PostgreSQL stores file metadata and version information, while MinIO handles the actual file objects.

**Celery** handles background tasks asynchronously, helping keep time-consuming operations away from the main request-response cycle.

Redis is also used for rate limiting and supporting background task infrastructure.

## 🔌 API Overview

The REST API is organized into separate modules for:

| Module | Description |
|---|---|
| Authentication | User authentication and token management |
| Users | User profile and account management |
| Files | File upload, download, and deletion |
| File Versions | Version history, comparison, and restoration |

Interactive API documentation is available through FastAPI's Swagger UI.

## 🧪 Testing

The project includes automated tests using **Pytest** and **HTTPX**.

Tests cover the main application functionality, including authentication, user operations, file management, and file versioning.

The latest test run completed successfully with **115 passing tests**.

## 🚀 Setup & Installation

### Prerequisites

- Docker
- Docker Compose

### 1. Clone the Repository

```bash
git clone <repository-url>
cd "File Management Service"
```

### 2. Configure Environment Variables

Create the environment files using the provided examples:

```bash
cp .env.example .env
cp .env.test.example .env.test
```

Update the required values in `.env` before running the application.

### 3. Start Services

```bash
docker compose up --build -d
```

### 4. Run Database Migrations

```bash
docker compose exec app alembic upgrade head
```

### 5. Access the API

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- MinIO Console: http://localhost:9001

## 🔄 CI/CD

GitHub Actions is used to automate the development workflow.

- **CI:** Builds the application environment and runs automated tests.
- **CD:** Builds the Docker image and publishes it to GitHub Container Registry (GHCR) after successful CI execution on the main branch.

## 📂 Project Structure

```text
File Management Service/
├── .github/
│   └── workflows/
├── alembic/
├── app/
│   ├── core/
│   ├── limiter/
│   ├── routers/
│   ├── schemas/
│   ├── services/
│   ├── storage/
│   ├── tests/
│   ├── worker/
│   ├── database.py
│   ├── main.py
│   └── models.py
├── nginx/
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## 👨‍💻 Author

**Mani Sepehri**

[GitHub](https://github.com/manialn)