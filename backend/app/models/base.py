"""为学习库的 ORM 模型提供同一个声明基类和表元数据。"""

from sqlalchemy.orm import DeclarativeBase

class Base(DeclarativeBase):
    pass
