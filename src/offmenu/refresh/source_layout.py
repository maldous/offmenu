"""Maintained source-layout-v2 handler routes; not dataset admission.

Historical capabilities.py and its old Git object pins stay immutable. These
current code pins bind migrated paths/imports for authored offline regression.
Old qualification fingerprints remain stale; ADMISSIONS stays empty.
"""
SOURCE_LAYOUT_VERSION = "offmenu-source-layout/2"
CURRENT_HANDLERS = {'afcd': ('tools/data-processing/import_afcd.py', 'a04f9d0a774c1ee6d023fa63d5d2de8a9f71ad11'),
 'ciqual': ('tools/data-processing/collect_national.py',
            'b332823879b82063dd57bece57b2b595f5e349b1'),
 'cnf': ('tools/data-processing/collect_cnf.py', '14e9dba1ad15e17c6eee039d74f53e887b3cbb7d'),
 'cofid': ('tools/data-processing/import_national_tables.py',
           'a20494d1f573e970493e9cfdc8b48ce1dc4eb07b'),
 'fineli': ('tools/data-processing/collect_next_national.py',
            '17c57b519f27f394207152ba8957b70e3790cb50'),
 'foodfiles': ('tools/data-processing/collect_next_national.py',
               '17c57b519f27f394207152ba8957b70e3790cb50'),
 'foodon': ('tools/data-processing/collect_foodon_definitions.py',
            'f4152707a7e7f964daa82c0b63098e301f4cee69'),
 'frida': ('tools/data-processing/collect_national.py', 'b332823879b82063dd57bece57b2b595f5e349b1'),
 'germany-bls': ('tools/data-processing/import_national_tables.py',
                 'a20494d1f573e970493e9cfdc8b48ce1dc4eb07b'),
 'matvaretabellen': ('tools/data-processing/collect_national.py',
                     'b332823879b82063dd57bece57b2b595f5e349b1'),
 'mext': ('tools/data-processing/collect_mext.py', 'b7410d4fe0624f0fe1903fd94f822848b2d841f0'),
 'overture-food-places': ('tools/data-processing/collect_overture.py',
                          '831a3123936c88a6dcddffdf12486bbd83477797'),
 'qudt-measurement-definitions': ('tools/data-processing/collect_measurement_terminology_20261014.py',
                                  '24faa8b5ae676fbe4790b2d9a90c6eca4d609084'),
 'recipe-expansion-20261014': ('tools/data-processing/collect_recipe_expansion_20261014.py',
                               '4b453beb0f7e9ed6514c96ed043e87c4a7edded7'),
 'sweden-food': ('tools/data-processing/collect_next_national.py',
                 '17c57b519f27f394207152ba8957b70e3790cb50'),
 'usda-files': ('tools/data-processing/normalize_usda.py',
                'a995c38c209257ed3147f43d7b8903b24de24d11'),
 'wikibooks': ('tools/data-processing/collect_wikibooks_live.py',
               '5542c028f49ba35da2171809ee74f7a64cb3e9da'),
 'wikidata-food-businesses': ('tools/data-processing/collect_business_references.py',
                              'f5ea7f7675dd31edef2a3b65122f1853f0c2e486'),
 'world-recipes': ('tools/data-processing/collect_world_recipes.py',
                   'bcb15838a15f282d1f3727911f98e776fa3565c5')}
CURRENT_NATIONAL = ('tools/data-processing/import_national_tables.py', 'a20494d1f573e970493e9cfdc8b48ce1dc4eb07b')
