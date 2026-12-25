/** Safe Markdown for concept pages: react-markdown (no raw HTML) + GFM.
 * [[...]] wikilinks are resolved against the release; broken ones are shown
 * struck through, never as fake links.
 */
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import ReactMarkdown, { defaultUrlTransform } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useRelease } from '../../lib/release';
import { buildTitleIndex, resolveWikiTarget, wikilinksToMarkdown } from '../../lib/wikilinks';

export default function Markdown({ text }: { text: string }) {
  const { bootstrap, areas } = useRelease();
  const titleIndex = useMemo(() => buildTitleIndex(bootstrap.concepts, areas), [bootstrap, areas]);
  const processed = useMemo(() => wikilinksToMarkdown(text || ''), [text]);

  return (
    <div className="prose-ikm">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        // ikm:// is internal and resolved below; the rest goes through the safe filter.
        urlTransform={(url) => (url.startsWith('ikm://') ? url : defaultUrlTransform(url))}
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith('ikm://')) {
              const target = decodeURIComponent(href.slice('ikm://'.length));
              const entry = resolveWikiTarget(target, titleIndex);
              if (entry) {
                return <Link to={`/kb/c/${entry.uid}/${entry.slug}`}>{children}</Link>;
              }
              return (
                <span className="text-faint line-through decoration-dotted" title="Link no resuelto en este release">
                  {children}
                </span>
              );
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {processed}
      </ReactMarkdown>
    </div>
  );
}