#!/bin/bash
# Download NBS official planned release calendar HTML files

urls=(
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918245.html nbs_cn_2008.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918246.html nbs_cn_2009.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918247.html nbs_cn_2010.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918248.html nbs_cn_2011.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918249.html nbs_cn_2012.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918250.html nbs_cn_2013.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918251.html nbs_cn_2014.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918252.html nbs_cn_2015.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918253.html nbs_cn_2016.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918254.html nbs_cn_2017.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918255.html nbs_cn_2018.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918256.html nbs_cn_2019.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918257.html nbs_cn_2020.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918258.html nbs_cn_2021.html"
"https://www.stats.gov.cn/sj/ljxxfb/202302/t20230222_1918259.html nbs_cn_2022.html"
"https://www.stats.gov.cn/xxgk/sjfb/fbrcb/202301/t20230105_1891483.html nbs_cn_2023.html"
"https://www.stats.gov.cn/xxgk/sjfb/fbrcb/202312/t20231229_1946090.html nbs_cn_2024.html"
"https://www.stats.gov.cn/xxgk/sjfb/fbrcb/202412/t20241230_1957931.html nbs_cn_2025.html"
"https://www.stats.gov.cn/xxgk/sjfb/fbrcb/202512/t20251224_1962137.html nbs_cn_2026.html"
)

for entry in "${urls[@]}"; do
  url=$(echo "$entry" | awk '{print $1}')
  fname=$(echo "$entry" | awk '{print $2}')
  echo "Downloading $fname from $url"
  curl -s -L -o "$fname" "$url" || wget -q -O "$fname" "$url"
  sleep 1
done

echo "NBS calendar downloads complete"
