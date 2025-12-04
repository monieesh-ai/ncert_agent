"""
Database initialization script
Creates all database tables
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db.session import engine, Base
from db.models import *

def init_database():
    """Create all database tables"""
    print("🔄 Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables created successfully!")

if __name__ == "__main__":
    print("=" * 60)
    print("NCERT AI Agent - Database Initialization")
    print("=" * 60)
    
    init_database()
    
    print("\n✨ Database setup complete!")
    print("You can now start the server with: python main.py")

