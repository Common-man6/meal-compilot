import json
with open('data/restaurants.json', encoding='utf-8') as f:
    d = json.load(f)
restaurants = d['restaurants']
print(f"Total restaurants: {len(restaurants)}")
print(f"Fields: {list(restaurants[0].keys())}")

# Check for answer-type fields
forbidden = ['shouldRecommend', 'expectedRank', 'isPlanB', 'willBeHot', 'bestFor', 'archetype', 'targetScene']
for r in restaurants:
    for f_name in forbidden:
        if f_name in r:
            print(f"WARNING: Found forbidden field '{f_name}' in {r['id']}")

# Show cuisine distribution
from collections import Counter
cuisines = Counter(r['cuisine'] for r in restaurants)
print(f"\nCuisine distribution:")
for c, n in cuisines.most_common():
    print(f"  {c}: {n}")
