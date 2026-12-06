from setuptools import setup

if __name__ == "__main__":
    setup(name="x", entry_points={"console_scripts": ["xcli = pkg.cli:main"]})
