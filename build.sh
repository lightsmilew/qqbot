#!/bin/bash

echo "QQ Bot Package Script"
echo "================================================"

echo ""
echo "Checking Python environment..."
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python3 not installed"
    exit 1
fi

python3 --version

echo ""
echo "Starting package process..."
python3 build.py

echo ""
echo "Package completed!"
echo "Output directory: dist/"
echo ""
