

# FinLedger - Financial Management Backend



FinLedger is a Django-based financial management and accounting backend designed to manage business records, customers, invoices, payments, and accounting journal entries.



The project provides REST APIs with authentication, financial transaction processing, and accounting validation using PostgreSQL.



## Features



- **Business Management** â€“ Manage business records and ownership.

- **Customer Management** â€“ Maintain customer information.

- **Invoice Management** â€“ Create and manage invoices.

- **Payment Management** â€“ Process payment results and track payment status.

- **Accounting System** â€“ Maintain journal entries and journal lines.

- **Double-Entry Bookkeeping** â€“ Record debit and credit transactions.

- **JWT Authentication** â€“ Secure API access using access and refresh tokens.

- **Data Validation** â€“ Validate financial amounts and transaction rules.

- **Transaction Safety** â€“ Use database transactions and locking to protect financial operations.

- **Automated Testing** â€“ Test business logic, accounting operations, and API functionality.



## Technology Stack



| Technology | Purpose |

|---|---|

| Python | Backend programming |

| Django | Backend framework |

| Django REST Framework | REST API development |

| PostgreSQL | Database |

| Simple JWT | Authentication |

| Gunicorn | Production application server |

| WhiteNoise | Static file serving |

| Git & GitHub | Version control |



## Project Structure



```text

FinLedger/

â”‚

â”œâ”€â”€ config/

â”‚   â”œâ”€â”€ settings.py

â”‚   â”œâ”€â”€ urls.py

â”‚   â”œâ”€â”€ asgi.py

â”‚   â””â”€â”€ wsgi.py

â”‚

â”œâ”€â”€ core/

â”‚   â”œâ”€â”€ migrations/

â”‚   â”œâ”€â”€ services/

â”‚   â”œâ”€â”€ models.py

â”‚   â”œâ”€â”€ serializers.py

â”‚   â”œâ”€â”€ views.py

â”‚   â”œâ”€â”€ urls.py

â”‚   â””â”€â”€ tests.py

â”‚

â”œâ”€â”€ manage.py

â”œâ”€â”€ requirements.txt

â”œâ”€â”€ .gitignore

â””â”€â”€ README.md

```



## Installation and Setup



### 1. Clone the repository



```bash

git clone https://github.com/karthik31102005/FinLedger.git

cd FinLedger

```



### 2. Create a virtual environment



```bash

python -m venv .venv

```



Activate it on Windows:



```powershell

.venv\\Scripts\\Activate.ps1

```



### 3. Install dependencies



```bash

pip install -r requirements.txt

```



### 4. Configure environment variables



Create a `.env` file in the project root directory.



Configure the following variables with your own local values:



```env

DJANGO_SECRET_KEY=your-secret-key

DJANGO_DEBUG=True

DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1



DB_NAME=finledger_db

DB_USER=postgres

DB_PASSWORD=your-database-password

DB_HOST=localhost

DB_PORT=5432

```



Never commit your `.env` file or expose your secret key and database password.



### 5. Run database migrations



```bash

python manage.py migrate

```



### 6. Start the development server



```bash

python manage.py runserver

```



The development server will be available at:



http://127.0.0.1:8000/



## Authentication



FinLedger uses JWT authentication through Django REST Framework and Simple JWT.



Obtain authentication tokens using:



```http

POST /api/token/

```



Refresh an access token using:



```http

POST /api/token/refresh/

```



Include the access token in authenticated API requests:



```http

Authorization: Bearer <access_token>

```



## Testing



Run the complete core application test suite:



```bash

python manage.py test core

```



The project has successfully passed **81 automated tests** during development.



## Deployment



Production deployment is being prepared using Render.



The live application URL and deployment details will be added after successful deployment.



## Version Control



GitHub Repository:



https://github.com/karthik31102005/FinLedger



## Author



**Pavan Karthikeya**



GitHub: https://github.com/karthik31102005



---



*FinLedger â€“ Building reliable financial management systems.*







