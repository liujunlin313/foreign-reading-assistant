"""Safe configuration check: never prints secrets or their fragments."""

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings

print(f"app_name_configured: {bool(settings.app_name)}")
print(f"database_url_configured: {bool(settings.database_url)}")
print(f"api_key_configured: {bool(settings.deepseek_api_key.strip())}")
print(f"model_configured: {bool(settings.deepseek_model.strip())}")
print(f"base_url_configured: {bool(settings.deepseek_base_url.strip())}")
print("secret_value_displayed: false")
