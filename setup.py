from setuptools import setup, find_packages
from Dingraia.VERSION import VERSION

setup(
    name='Dingraia',
    version=VERSION,
    packages=['Dingraia'] + ['Dingraia.' + pkg for pkg in find_packages('Dingraia')],
    author='MeiHuaGuangShuo',
    author_email='meihuaguangshuo@gmail.com',
    description='A Dingtalk robot framework based on Python, supported http and stream mode.',
    long_description='A Dingtalk robot framework, easier to use.',
    install_requires=[
        "loguru",
        "requests",
        "aiohttp",
        "pycryptodome",
        "websockets",
        "rich",
        "deprecation"
    ],
    python_requires='>3.7',
    zip_safe=True,
)
