import unittest
from anecdotes_auto.catalogues_archives import loc_record,met_record,RECIPES
class CatalogueTests(unittest.TestCase):
    def test_loc_uses_documented_resource_url(self):
        recipe=RECIPES['little-nemo-reves-journal']
        url='https://cdn.loc.gov/service/pnp/ppmsca/05700/05788v.jpg'
        data={'item':{'title':'Little Nemo in Slumberland','contributors':['McCay, Winsor'],
            'date':'1909','rights_advisory':['No known restrictions on publication.']},
            'resources':[{'files':[[{'url':url}]]}]}
        self.assertEqual(loc_record(data,recipe,'2004672673','05788',1909)['urls'],[url])
        data['item']['rights_advisory']=['Rights unknown']
        self.assertIsNone(loc_record(data,recipe,'2004672673','05788',1909))
        data['item']['rights_advisory']=['No known restrictions on publication.']
        data['item']['date']='1950'
        self.assertIsNone(loc_record(data,recipe,'2004672673','05788',1909))
    def test_met_requires_open_image_and_exact_series(self):
        recipe=RECIPES['daumier-macaire-metiers']
        obj={'objectID':639308,'isPublicDomain':True,'artistDisplayName':'Honoré Daumier',
            'title':'Robert-Macaire, from Caricaturana','primaryImage':'https://images.metmuseum.org/a.jpg'}
        self.assertEqual(met_record(obj,recipe)['id'],'met:639308')
        obj['isPublicDomain']=False
        self.assertIsNone(met_record(obj,recipe))
