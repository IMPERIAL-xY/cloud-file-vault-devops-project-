# S3 File Vault

A personal profile website hosted on **AWS EC2** that stores and serves files from a **private Amazon S3 bucket**. Upload files from the browser, list them, preview them inside the page, download them, or delete them.

Built as a beginner-friendly DevOps / cloud project by **Sachin**.

## Features
- Profile front page (responsive, Bootstrap 5)
- Upload files straight to S3 (type check, 10 MB limit, sanitized file names)
- File list with name, size and upload time, read live from S3
- **View** images, PDFs and text files inside the website (popup preview)
- Download and delete files
- `/health` endpoint for monitoring
- Runs as a `systemd` service behind Nginx and Gunicorn

## Architecture

```
Browser --> Nginx (port 80) --> Gunicorn --> Flask app --> IAM Role --> S3 bucket (private)
                              (EC2, Ubuntu)
```

## Tech stack
| Layer | Tool |
|-------|------|
| Cloud | AWS EC2, S3, IAM |
| Backend | Python, Flask, boto3 |
| Web server | Nginx, Gunicorn, systemd |
| Frontend | HTML, Bootstrap 5, vanilla JavaScript |

## Security design
1. **IAM Role, no access keys:** the EC2 instance gets S3 permissions from an attached role, so no AWS keys exist in the code or repo.
2. **Least privilege:** the policy allows only four S3 actions, only on this bucket (`deploy/iam-policy.json`).
3. **Private bucket:** *Block all public access* stays ON. Files open through **presigned URLs** that expire after 5 minutes.
4. **Upload safety:** allowed file types only, `secure_filename`, 10 MB limit (enforced by Flask and Nginx).
5. **Secrets in environment variables:** `.env` is git-ignored and never committed.

> This demo has **no login**. Anyone who knows the server address can use the vault. Do not store private files in it, or add authentication first.

## Project structure
```
s3-file-vault/
├── app.py                 # Flask backend (routes, S3 logic)
├── requirements.txt       # Python dependencies
├── .env.example           # sample settings (copy to .env)
├── .gitignore
├── LICENSE
├── templates/
│   ├── base.html          # common layout
│   ├── index.html         # profile page
│   └── vault.html         # upload, list, preview
└── deploy/
    ├── setup.sh           # one-command server setup
    ├── vault.service      # systemd unit (reference)
    ├── nginx-vault.conf   # Nginx site config
    └── iam-policy.json    # least-privilege S3 policy
```

## Build it yourself (step by step)

### Part 1: AWS Console

**1. Create the S3 bucket**
1. S3 → **Create bucket**. Pick a globally unique name, for example `yourname-vault-4821`.
2. Choose a region and **write it down** (for example `ap-southeast-2`). You will need it later.
3. Keep **Block all public access = ON**.
4. Create the bucket.

**2. Create the IAM policy**
1. IAM → **Policies** → **Create policy** → **JSON** tab.
2. Paste the contents of `deploy/iam-policy.json`.
3. Replace **both** `YOUR-BUCKET-NAME` values with your real bucket name.
4. Name it `S3VaultPolicy` and create it.

**3. Create the IAM role for EC2**
1. IAM → **Roles** → **Create role** → **AWS service** → **EC2**.
2. Attach `S3VaultPolicy`.
3. Name it `EC2-S3-Vault-Role`.

**4. Launch the EC2 instance**
1. EC2 → **Launch instance**: Ubuntu Server 22.04 or 24.04, `t3.micro` or `t2.micro` (free-tier eligible).
2. Security group rules: **HTTP 80** from Anywhere, **HTTPS 443** from Anywhere, and **SSH 22 from My IP**.
3. Advanced details → **IAM instance profile** → `EC2-S3-Vault-Role`.
4. Launch, then wait until the status checks pass.

### Part 2: Server

Connect with **EC2 Instance Connect** (EC2 → select instance → **Connect**), then run:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/YOUR-USERNAME/s3-file-vault.git ~/vault
cd ~/vault
bash deploy/setup.sh
```

The script asks for your **bucket name** and **bucket region**, then installs everything, creates the `.env`, starts the app as a service and configures Nginx.

Open `http://<EC2-PUBLIC-IP>` in your browser (type `http://`, not `https://`) and check `http://<EC2-PUBLIC-IP>/health`.

### Manual setup (what the script does)
```bash
sudo apt update
sudo apt install -y python3-pip python3-venv nginx
cd ~/vault
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
nano .env     # set S3_BUCKET and AWS_REGION (must match the bucket's region)

sudo cp deploy/vault.service /etc/systemd/system/vault.service   # edit User/paths if your folder differs
sudo systemctl daemon-reload
sudo systemctl enable --now vault

sudo cp deploy/nginx-vault.conf /etc/nginx/sites-available/vault
sudo ln -sf /etc/nginx/sites-available/vault /etc/nginx/sites-enabled/vault
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

## Test checklist
1. The profile page loads.
2. Upload an image: "Uploaded ... to S3" appears and the file is listed.
3. The file exists in the S3 console under the `vault/` folder.
4. **View** opens the image inside a popup. Try a PDF as well.
5. **Download** saves the file.
6. **Delete** removes it from the list and from S3.
7. `curl http://localhost/health` prints `{"status":"ok",...}`.

## Troubleshooting (real issues I hit)
| Problem | Cause and fix |
|---------|---------------|
| "Could not load files" or "Upload failed", log shows `AccessDenied` | The IAM policy has the wrong bucket name, or the role is not attached to the instance (EC2 → Actions → Security → Modify IAM role) |
| View / Download shows XML `AuthorizationQueryParametersError` | `AWS_REGION` does not match the bucket's region. Find the real region: `curl -sI https://YOUR-BUCKET.s3.amazonaws.com \| grep -i x-amz-bucket-region` |
| `Unit vault.service not found` | The service was never created. Run `bash deploy/setup.sh` |
| `KeyError: 'S3_BUCKET'` | `.env` is missing or empty. Check `cat ~/vault/.env`, then `sudo systemctl restart vault` |
| 502 Bad Gateway | The app crashed. Run `sudo journalctl -u vault -n 30 --no-pager` |
| Site does not open | Use `http://` not `https://`, and check the security group allows HTTP 80 |
| Edited a file but nothing changed | `sudo systemctl restart vault`, then hard-refresh the browser (Ctrl+Shift+R) |

## Clean up (avoid AWS charges)
1. EC2 → **Terminate** the instance.
2. S3 → **Empty** the bucket, then **Delete** it.
3. IAM → delete the role and policy.
4. Create a $1 **AWS Budget** alert so charges never surprise you.

## What I learned
- Using IAM roles instead of access keys
- Presigned URLs for private S3 objects, and why the signing region must match the bucket's region
- Running a Python app in production with Gunicorn, systemd and Nginx
- Debugging real AWS errors from application logs

## Future improvements
- Login/authentication for the vault page
- HTTPS with a domain and Let's Encrypt (certbot)
- CI/CD with GitHub Actions
- Terraform for the whole infrastructure
- CloudWatch alarms and an AWS budget alert

## Screenshots
Add your images to a `docs/` folder and link them here:

```
![Profile page](docs/profile.png)
![Vault page](docs/vault.png)
```

## License
MIT. See `LICENSE`.

## Author
**Sachin** - Aspiring Backend and Cloud/DevOps Engineer
GitHub: https://github.com/YOUR-USERNAME
