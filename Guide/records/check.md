pass

# Workspace consolidation check

- Compared all ten protected paths against the original SHA-256 manifest. Both applications, both launchers, both public readmes, the test suite, Mac requirements, release ZIP, and update history matched.
- Verified the 51 maintenance files in the previous-layout backup against the original file bytes before retiring the old paths. The earlier backup also passed its ZIP integrity check.
- Checked local Markdown paths, section links, and contract inputs. Walked the Part 2 bibliography route to its regression tests and the Mac release route to its manifest and ZIP.
- Ran the standard suite on Windows with Python 3.12.14, temporary app storage, and the command `python tests/test_tables.py -v`. Of 54 tests, 47 passed. Six desktop Word tests and one optional source-document test were skipped.
