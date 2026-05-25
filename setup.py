import os
from setuptools import setup, find_packages

# Read the contents of README.md for the long description
with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="zerollm",
    version="1.0.0",
    description="The easiest way to use completely free LLMs via OpenRouter in Python.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Hassan AL-Naqeeb",
    author_email="hassanalnaqeeb667@gmail.com",
    url="https://github.com/H55an/ZeroLLM",
    packages=find_packages(),
    install_requires=["requests"],
    keywords=['ai', 'llm', 'free', 'openrouter', 'gpt', 'zerollm', 'router', 'ai-agents'],
    python_requires='>=3.7',
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
)