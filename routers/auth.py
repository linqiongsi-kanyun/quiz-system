import bcrypt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jose import JWTError, jwt
from datetime import datetime, timedelta
from database import get_db
from models import Admin
from schemas import Token, AdminLogin
from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, ADMIN_USERNAME, ADMIN_PASSWORD

router = APIRouter(prefix="/api/auth", tags=["认证"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def hash_password(pwd: str) -> str:
    return bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()

def verify_password(pwd: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pwd.encode(), hashed.encode())
    except Exception:
        return False

def create_token(username: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": username, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_admin(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="无效令牌")
    except JWTError:
        raise HTTPException(status_code=401, detail="令牌已过期或无效")
    result = await db.execute(select(Admin).where(Admin.username == username))
    admin = result.scalar_one_or_none()
    if not admin:
        raise HTTPException(status_code=401, detail="管理员不存在")
    return admin

@router.post("/login", response_model=Token)
async def login(form: AdminLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Admin).where(Admin.username == form.username))
    admin = result.scalar_one_or_none()
    if not admin or not verify_password(form.password, admin.hashed_password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return Token(access_token=create_token(admin.username))

@router.post("/change-password")
async def change_password(
    old_password: str, new_password: str,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db)
):
    if not verify_password(old_password, current_admin.hashed_password):
        raise HTTPException(status_code=400, detail="旧密码错误")
    current_admin.hashed_password = hash_password(new_password)
    await db.commit()
    return {"message": "密码修改成功"}

async def ensure_default_admin(db: AsyncSession):
    result = await db.execute(select(Admin).where(Admin.username == ADMIN_USERNAME))
    if not result.scalar_one_or_none():
        admin = Admin(
            username=ADMIN_USERNAME,
            hashed_password=hash_password(ADMIN_PASSWORD)
        )
        db.add(admin)
        await db.commit()
        print(f"✅ 已创建默认管理员: {ADMIN_USERNAME} / {ADMIN_PASSWORD}")
