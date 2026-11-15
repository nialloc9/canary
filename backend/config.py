import os


config = {
  "app_name": os.environ.get("APP_NAME", "canary"),
  "github": {
    # Pensieve's own GitHub account: customer repos are created under this owner.
    # The token needs repo + workflow scopes (classic) or the equivalent fine-grained permissions.
    "token": os.environ.get("GITHUB__TOKEN"),
    "owner": os.environ.get("GITHUB__OWNER"),
  },
  "security": {
    "auth" : {
      "jwt_secret": os.environ.get("AUTH_JWT__SECRET", "your_jwt_secret_here"),
      "expires_in": int(os.environ.get("AUTH_JWT__EXPIRES_IN", 3600 * 24 * 360))  # default 360 days
    },
    "encryption": {
      # Fernet key (urlsafe base64, 32 bytes) used to encrypt customer credentials at rest.
      # Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
      "key": os.environ.get("ENCRYPTION__KEY"),
    }
  }
}