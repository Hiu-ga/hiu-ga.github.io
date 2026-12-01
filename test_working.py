import unittest
from working_core import deduplicate
from sync_working import parse_arxiv,parse_cepr,merge_records,date
def paper(source,pid,url,title='Example',doi=None,**more):return {'source':source,'id':pid,'url':url,'title':title,'doi':doi,'authors':[{'name':'Ming Hu','affiliations':[]}],'postedDate':None,'updatedDate':None,'methods':[],'sourceUrls':[url],**more}
class WorkingTests(unittest.TestCase):
 def test_explicit_arxiv_links_merge_and_dates_remain_per_source(self):
  a=paper('ARXIV','arxiv:2501.12345','https://arxiv.org/abs/2501.12345',doi='10.48550/arxiv.2501.12345',postedDate='2025-01-01',updatedDate='2026-02-02')
  b=paper('AUTHOR','home:1','https://arxiv.org/abs/2501.12345v2',sourcePage='https://example.edu/papers')
  result=deduplicate([a,b]);self.assertEqual(len(result),1);p=result[0];self.assertEqual(p['firstPostedDate'],'2025-01-01');self.assertEqual(p['lastRevisionDate'],'2026-02-02');self.assertIsNone(next(v for v in p['versions'] if v['source']=='AUTHOR')['postedDate'])
 def test_equal_titles_are_candidates_not_merges(self):
  a=paper('SSRN','ssrn:1','https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1',doi='10.2139/ssrn.1');b=paper('CEPR','cepr:1','https://cepr.org/paper/1')
  result=deduplicate([a,b]);self.assertEqual(len(result),2);self.assertEqual(len(result[0]['possibleVersions']),1)
 def test_cross_source_ssrn_alias_preserves_legacy_bookmark(self):
  a=paper('SSRN','ssrn:1','https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1',doi='10.2139/ssrn.1');b=paper('AUTHOR','home:1',a['url'])
  p=deduplicate([b,a])[0];self.assertEqual(p['key'],a['doi']);self.assertIn('home:1',p['aliases'])
 def test_empty_refresh_keeps_prior_records_and_dates(self):
  old=paper('NBER','nber:1','https://www.nber.org/papers/w1',postedDate='2025-02',summary='Verified');rows={old['id']:old}
  self.assertEqual(merge_records(rows,[]),rows);p=paper('NBER','new',old['url']);merge_records(rows,[p]);self.assertEqual(len(rows),1);self.assertEqual(rows['nber:1']['postedDate'],'2025-02');self.assertEqual(rows['nber:1']['summary'],'Verified')
 def test_arxiv_first_version_and_associated_publisher_doi_are_distinct(self):
  xml='<feed xmlns="http://www.w3.org/2005/Atom" xmlns:x="http://arxiv.org/schemas/atom"><entry><id>http://arxiv.org/abs/2501.12345v3</id><title>Example</title><author><name>A. Researcher</name></author><published>2025-01-10T00:00:00Z</published><updated>2026-02-12T00:00:00Z</updated><x:doi>10.1234/journal.1</x:doi><category term="math.OC"/></entry></feed>'
  p=parse_arxiv(xml)[0];self.assertEqual(p['postedDate'],'2025-01-10');self.assertEqual(p['updatedDate'],'2026-02-12');self.assertEqual(p['doi'],'10.48550/arxiv.2501.12345');self.assertEqual(p['publishedDoi'],'10.1234/journal.1');self.assertEqual(p['version'],'v3')
 def test_cepr_rss_authors_and_publication_date(self):
  xml='<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item><title>AI and Prices</title><link>https://cepr.org/paper/1</link><dc:creator>Jane Doe</dc:creator><dc:creator>John Doe</dc:creator><pubDate>Mon, 30 Nov 2026 12:00:00 +0000</pubDate></item></channel></rss>'
  p=parse_cepr(xml)[0];self.assertEqual(len(p['authors']),2);self.assertEqual(p['postedDate'],'2026-11-30');self.assertIsNone(p['updatedDate'])
 def test_date_precision_is_not_fabricated(self):
  self.assertEqual(date('2026'),'2026');self.assertEqual(date('2026/11'),'2026-11');self.assertIsNone(date('Unknown'))
if __name__=='__main__':unittest.main()
