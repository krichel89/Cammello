"""0.19.6: the description lint must not flag correct tags.
Run: QT_QPA_PLATFORM=offscreen python3 test_lint_0196.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cammello.sdc import find_description_issues as lint

fails = []


def check(label, ok):
    print(('ok   ' if ok else 'FAIL ') + label)
    if not ok:
        fails.append(label)


check('depicts_override= is fine',
      lint('depicts_override=not_applicable') == [])
check('other correct tags are fine',
      lint('depicts=Q1\ncaption_de=x\ncreator=Q5\ncreated_during=Q2\n'
           'license=cc-by-4.0\ngallery_suffix=x') == [])
check('wrong separators are still reported',
      all(len(lint(t)) == 1 for t in
          ('depicts_Q1', 'depicts_override:x', 'creator_Q1',
           'caption_de:x')))
check('misspelled category is still reported',
      len(lint('[[Categroy:X]]')) == 1)
print('FAILED: %s' % fails if fails else 'ALL OK')
sys.exit(1 if fails else 0)
