from app.config import settings


async def test_public_config_exposes_runtime_branding(client):
    response = await client.get("/api/v1/config/public")

    assert response.status_code == 200
    assert response.json() == {
        "app_name": settings.app_name,
        "mail_domain": settings.mail_domain,
    }
