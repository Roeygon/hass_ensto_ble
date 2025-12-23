#!/usr/bin/env python3
import json
import sys

# Read the entity registry
with open('/config/.storage/core.entity_registry', 'r') as f:
    data = json.load(f)

# Count before
before_count = len(data['data']['entities'])
print(f"Total entities before: {before_count}")

# IDs to remove
ids_to_remove = ['9548b612eaa22aca48d773475a6559cb', '57b04b4a9ca15846c3c36d6acdb425fd']

# Filter out the orphaned energy sensors
original_entities = data['data']['entities']
data['data']['entities'] = [
    e for e in original_entities
    if e.get('id') not in ids_to_remove
]

# Count after
after_count = len(data['data']['entities'])
removed_count = before_count - after_count
print(f"Total entities after: {after_count}")
print(f"Removed: {removed_count} orphaned energy sensors")

if removed_count > 0:
    # Write back
    with open('/config/.storage/core.entity_registry', 'w') as f:
        json.dump(data, f, indent=2)
    print("Entity registry updated successfully!")
    print("Please restart Home Assistant to apply changes.")
else:
    print("No entities were removed.")
