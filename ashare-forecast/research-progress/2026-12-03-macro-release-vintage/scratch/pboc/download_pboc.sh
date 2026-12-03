#!/bin/bash
# Download PBOC list pages

echo "Downloading PBOC page 1"
curl -s -L -o page_1.html "https://www.pbc.gov.cn/diaochatongjisi/116219/116225/index.html"
sleep 1

for n in {2..38}; do
  echo "Downloading PBOC page $n"
  curl -s -L -o "page_${n}.html" "https://www.pbc.gov.cn/diaochatongjisi/116219/116225/11871-${n}.html"
  sleep 1
done

echo "PBOC downloads complete"
