#!/usr/bin/env python3
"""Regression tests for actual Cascades metadata import resolution, not a QML engine."""
import importlib.util,pathlib,tempfile,unittest
path=pathlib.Path(__file__).with_name('check-qml.py')
spec=importlib.util.spec_from_file_location('qmlcheck',path);check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)
class Imports(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.exports=check.load_type_exports()
 def tearDown(self):self.tmp.cleanup()
 def errors(self,source):
  file=self.root/'Root.qml';file.write_text(source)
  return check.imported_type_errors(str(file),source,check.strip_comments_strings(source),self.exports)
 def test_original_52_connections_without_qtquick_rejected(self):
  errors=self.errors('import bb.cascades 1.4\nNavigationPane { attachedObjects: [Connections { target: _api }] }')
  self.assertTrue(any('Connections' in e and 'QtQuick 1.0' in e for e in errors),errors)
 def test_explicit_qtquick_import_resolves_connections(self):
  self.assertEqual(self.errors('import bb.cascades 1.4\nimport QtQuick 1.0\nNavigationPane { attachedObjects: [Connections {}] }'),[])
 def test_53_property_pin_has_no_qtquick_dependency(self):
  self.assertEqual(self.errors('import bb.cascades 1.4\nNavigationPane { property bool signedIn: _api.loggedIn\nonSignedInChanged: {} }'),[])
 def test_minor_version_hides_later_types(self):
  self.assertTrue(self.errors('import QtQuick 1.0\nApplication {}'))
  self.assertEqual(self.errors('import QtQuick 1.1\nApplication {}'),[])
 def test_major_version_cannot_borrow_qt4_types(self):self.assertTrue(self.errors('import QtQuick 2.0\nConnections {}'))
 def test_alias_requires_qualified_type(self):
  self.assertEqual(self.errors('import bb.cascades 1.4 as C\nC.Container {}'),[])
  self.assertTrue(self.errors('import bb.cascades 1.4 as C\nContainer {}'))
 def test_other_file_import_does_not_leak(self):
  (self.root/'Other.qml').write_text('import QtQuick 1.0\nConnections {}')
  self.assertTrue(self.errors('import bb.cascades 1.4\nConnections {}'))
 def test_unrelated_directory_components_do_not_leak(self):
  other=self.root/'other';other.mkdir();(other/'Foreign.qml').write_text('import bb.cascades 1.4\nContainer {}')
  self.assertTrue(self.errors('import bb.cascades 1.4\nForeign {}'))
  self.assertEqual(self.errors('import bb.cascades 1.4\nimport "other"\nForeign {}'),[])
 def test_enum_namespace_cannot_leak_from_unimported_module(self):
  self.assertTrue(self.errors('import QtQuick 1.0\nItem { property variant missing: FontSize.Small }'))
  self.assertEqual(self.errors('import bb.cascades 1.4\nLabel { textStyle.fontSize: FontSize.Small }'),[])
 def test_commented_import_cannot_register_type(self):
  self.assertTrue(self.errors('import bb.cascades 1.4\n/*\nimport QtQuick 1.0\n*/\nConnections {}'))
if __name__=='__main__':unittest.main(verbosity=2)
