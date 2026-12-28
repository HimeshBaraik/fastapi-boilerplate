from app.core.security import create_access_token, create_refresh_token

token = create_access_token(subject="123")
token2 = create_refresh_token(subject="123")

print(token)
print(token2)