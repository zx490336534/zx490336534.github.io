import unittest
from blog_discovery import editorial_source_url

class EditorialSource(unittest.TestCase):
    base='https://github.com/zx490336534/zx490336534.github.io/releases/download/article-videos-remaster-20261211-0112/'
    def test_absent_preserves_old_pages(self):
        self.assertEqual(editorial_source_url({'src':'/videos/article-media/demo-xiaoxiao.mp4'},'demo'),'')
    def test_paired_exact(self):
        src=self.base+'demo-xiaoxiao.mp4'; sidecar=self.base+'demo-source.tar.gz'
        self.assertEqual(editorial_source_url({'src':src,'editable_source':sidecar},'demo'),sidecar)
    def test_reject_unpaired_or_unsafe(self):
        good=self.base+'demo-xiaoxiao.mp4'; sidecar=self.base+'demo-source.tar.gz'
        for a,b in [(good,self.base+'other-source.tar.gz'),(good,sidecar+'?x=1'),
                    (good,sidecar.replace('0112','0111')), (good, None),
                    ('/videos/article-media/demo-xiaoxiao.mp4',sidecar), (None,sidecar),
                    (good.replace('github.com','other.invalid'),sidecar)]:
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                editorial_source_url({'src':a,'editable_source':b},'demo')
if __name__=='__main__': unittest.main()
