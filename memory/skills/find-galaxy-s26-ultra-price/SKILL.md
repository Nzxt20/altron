---
name: find-galaxy-s26-ultra-price
description: узнать текущую цену Samsung Galaxy S26 Ultra на официальном сайте Samsung US
version: 1
---

1. curl -sL -m 20 -A "Mozilla/5.0" "https://www.samsung.com/us/smartphones/galaxy-s26-ultra/buy/" -o /tmp/samsung_s26.html
2. grep -oE '\$[0-9]{1,3}(,[0-9]{3})*(\.[0-9]{2})?' /tmp/samsung_s26.html | sort -u
3. grep -oE '.{0,100}\$[0-9]{1,3}(,[0-9]{3})*(\.[0-9]{2})?.{0,100}' /tmp/samsung_s26.html | head -10
4. python3 -c "
import re, json
with open('/tmp/samsung_s26.html') as f:
    t = f.read()
prices = re.findall(r'\$[0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?', t)
print('Unique prices:', sorted(set(prices)))
"
5. curl -sL -m 20 -A "Mozilla/5.0" "https://en.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&titles=Samsung_Galaxy_S26_Ultra&format=json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
pages = d.get('query', {}).get('pages', {})
for p in pages.values():
    print(p.get('extract', '')[:2000])
" 2>/dev/null | grep -iE 'price|usd|\$' | head -5
6. curl -sL -m 20 -A "Mozilla/5.0" "https://www.g
