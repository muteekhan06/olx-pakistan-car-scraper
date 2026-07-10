from sqlalchemy import create_engine, Column, String, Integer, Text, TIMESTAMP
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.sql import func
import config

Base = declarative_base()

class CarListing(Base):
    __tablename__ = 'car_listings'

    ad_id = Column(String(50), primary_key=True)
    url = Column(String(255), nullable=False)
    title = Column(String(255))
    price = Column(String(50))
    make = Column(String(100))
    model = Column(String(100))
    year = Column(String(50))
    variant = Column(String(100))
    mileage = Column(String(50))
    fuel_type = Column(String(50))
    transmission = Column(String(50))
    condition_status = Column(String(50))
    color = Column(String(50))
    number_of_owners = Column(String(50))
    car_documents = Column(String(50))
    body_type = Column(String(50))
    number_of_seats = Column(String(50))
    registration_city = Column(String(100))
    assembly = Column(String(50))
    features = Column(Text)
    description = Column(Text)
    scraped_at = Column(TIMESTAMP, server_default=func.now())

def init_db():
    engine = create_engine(config.DATABASE_URL)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()
