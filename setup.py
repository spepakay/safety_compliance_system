"""Setup script for Safety Compliance System"""
from setuptools import setup, find_packages

setup(
    name="safety_system",
    version="1.0.0",
    author="Safety System Team",
    description="Industrial Safety Compliance Monitoring System",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.8",
    install_requires=[
        "torch>=2.0.0",
        "torchvision>=0.15.0",
        "ultralytics>=8.0.0",
        "opencv-python>=4.8.0",
        "numpy>=1.24.0",
        "pymongo>=4.5.0",
        "aiohttp>=3.8.0",
        "pyyaml>=6.0",
    ],
    extras_require={
        "dev": ["pytest", "black", "flake8"],
    },
)
