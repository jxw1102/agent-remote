#!/usr/bin/env python3
"""Regression for the Qt4 device startup failure, without requiring a phone."""
import importlib.util,pathlib,re
root=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('qmlcheck',root/'check-qml.py')
check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)
source=(root.parent/'assets/WorkshopMain.qml').read_text()
assert not check.list_separator_errors(check.strip_comments_strings(source))
broken=re.sub(r'((?:LoginSheet\s*\{\s*id:\s*loginSheet|WorkshopSettings\s*\{\s*id:\s*settingsSheet);\s*api:\s*[^}]+\}),',r'\1',source)
expected=[i for i,line in enumerate(broken.splitlines(),1) if 'WorkshopSettings { id: settingsSheet;' in line or 'WorkshopNewSession {' in line]
assert check.list_separator_errors(check.strip_comments_strings(broken))==expected
assert not check.list_separator_errors('items: [ One { nested: Two {} }, Three {} ]')
assert check.list_separator_errors('items: [ One { nested: Two {} } Three {} ]')==[1]
print('PASS: fixed lists accepted; missing commas rejected at exact following-object lines; nested objects distinguished')
