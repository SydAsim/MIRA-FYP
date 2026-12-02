# EC2 Deployment

For Ubuntu 24.04 on EC2, keep the deployment `.env` in the repository root and run:

```bash
bash scripts/deploy_ec2.sh
```

The script installs Docker Engine and the Compose plugin if needed, requires non-empty `DATABASE_URL`, `SIMULATOR_DATABASE_URL`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and `GOOGLE_API_KEY`, and generates a mode-`0600` `.env.runtime` with Docker-network database URLs. It builds and starts `docker-compose.prod.yml`; PostgreSQL ports remain private, while the web app and API bind to ports 3000 and 8000.

The browser API and WebSocket URLs are compiled with the instance's public IPv4 address. Re-run the script after the instance's public IP changes. The API applies Alembic migrations before starting.

The EC2 security group must allow inbound TCP 22, 3000, and 8000. Restrict these sources to trusted IP ranges for non-demo use; public HTTP and SSH expose the services to the internet.
