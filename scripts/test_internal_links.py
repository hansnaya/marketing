import json
import tempfile
import unittest
from pathlib import Path
from internal_links import plain_paragraphs, insert_links, already_linked, add_links

P1 = '검색엔진 최적화 방법을 이해하면 검색 결과의 문서 구조를 개선하는 데 도움이 됩니다.'
P2 = '키워드 조사 방법을 먼저 익히면 독자가 필요한 정보를 찾는 과정이 한층 명확해집니다.'
P3 = '웹페이지 색인 과정을 확인하면 검색엔진이 문서를 발견하는지 판단할 수 있습니다.'
OLD = '검색엔진 최적화 가이드를 읽으면 사이트를 운영하는 데 필요한 기본 원칙을 이해할 수 있습니다.'
C1 = {'ref': '2026-12-01-seo', 'slug': 'seo'}
C2 = {'ref': '2026-12-02-keywords', 'slug': 'keywords'}


class InternalLinksTest(unittest.TestCase):
    def test_context_and_duplicate(self):
        text = P1 + '\n\n' + P2 + '\n\n' + P3
        options = [{'id': 0, 'paragraph': 0, 'anchor': '검색엔진 최적화 방법'},
                   {'id': 0, 'paragraph': 2, 'anchor': '웹페이지 색인 과정'},
                   {'id': 1, 'paragraph': 1, 'anchor': '키워드 조사 방법'},
                   {'id': 99, 'paragraph': 2, 'anchor': '웹페이지 색인 과정'}]
        out, edits = insert_links(text, plain_paragraphs(text), options, [C1,C2], 4)
        self.assertEqual(len(edits), 2)
        self.assertIn('[검색엔진 최적화 방법]({% post_url 2026-12-01-seo %})', out)
        self.assertIn('[키워드 조사 방법]({% post_url 2026-12-02-keywords %})', out)
        self.assertEqual(out.count('post_url 2026-12-01-seo'), 1)
        self.assertEqual(insert_links(out, plain_paragraphs(out), options, [C1,C2], 4)[0], out)

    def test_existing_absolute_or_relative_link(self):
        for url in ['https://hansnaya.github.io/marketing/posts/seo/', '/marketing/posts/seo', '{% post_url 2026-12-01-seo %}']:
            self.assertTrue(already_linked('[기존](' + url + ')', C1))
        self.assertFalse(already_linked('[기존](/marketing/posts/seo-other/)', C1))

    def test_skip_markup_and_sources(self):
        body = '## 제목\n\n' + P1 + '\n\n~~~python\n\n' + P2 + '\n\n~~~\n\n' + P3 + ' [1][2]\n\n## 참고 자료\n\n' + P2
        ps = plain_paragraphs(body)
        self.assertEqual([p['text'] for p in ps], [P1, P3 + ' [1][2]'])
        out, edits = insert_links(body, ps, [{'id':0,'paragraph':0,'anchor':'없는 문구'}], [C1], 4)
        self.assertEqual(out, body)
        self.assertFalse(edits)

    def test_reverse_preserves_header_and_report(self):
        header = '---\r\ntitle: 기존 글\r\ndate: 2026-12-01\r\n---\r\n\r\n'
        candidate = dict(C1, path='2026-12-01-seo.md', header=header, body=OLD+'\r\n',
                         title='기존 글', description='SEO', tags=['SEO'], categories=['SEO'], excerpt=OLD)
        def fake(name, *args, **kwargs):
            if name == 'internal_link_shortlist':
                return {'ids': [0, 0, 99]}
            return {'forward':[{'id':0,'paragraph':0,'anchor':'검색엔진 최적화 방법'}],
                    'reverse':[{'id':0,'paragraph':0,'anchor':'검색엔진 최적화 가이드'}],
                    'related':[0]}
        with tempfile.TemporaryDirectory() as temp:
            preview = Path(temp)
            result = add_links(P1, {'keyword':'SEO','slug':'new'}, {'title':'새 글','description':'SEO'},
                               [candidate], fake, preview, '2026-12-15-new')
            self.assertEqual(result.count('post_url'), 1)
            old = (preview/'reverse'/candidate['path']).read_bytes().decode()
            self.assertTrue(old.startswith(header))
            self.assertEqual(old, header+OLD.replace('검색엔진 최적화 가이드','[검색엔진 최적화 가이드]({% post_url 2026-12-15-new %})')+'\r\n')
            report = json.loads((preview/'internal-links.json').read_text())
            self.assertEqual(len(report['forward']), 1)
            self.assertEqual(len(report['reverse']), 1)
            self.assertEqual(report['related'], [])

    def test_no_candidates(self):
        with tempfile.TemporaryDirectory() as temp:
            def forbidden(*args, **kwargs):
                self.fail('No AI calls expected')
            self.assertEqual(add_links(P1, {}, {}, [], forbidden, Path(temp), '2026-12-15-new'), P1)


if __name__ == '__main__':
    unittest.main()
