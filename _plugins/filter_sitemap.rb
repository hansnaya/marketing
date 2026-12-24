# frozen_string_literal: true

require "nokogiri"
require "set"
require "uri"

# Filter only the generated XML. Keep Google verification and archive pages live.
Jekyll::Hooks.register :site, :post_render do |site|
  sitemap = site.pages.find { |page| page.url == "/sitemap.xml" }
  next unless sitemap && sitemap.output

  base = site.config.fetch("baseurl", "").to_s.chomp("/")
  tag_prefix = "#{base}/tags/"
  eligible_tags = site.tags.each_with_object(Set.new) do |(tag, posts), paths|
    next if posts.size < 2

    paths.add("#{tag_prefix}#{Jekyll::Utils.slugify(tag)}/")
  end

  xml = Nokogiri::XML(sitemap.output) { |config| config.strict.nonet }
  seen = Set.new
  xml.xpath("/*[local-name()='urlset']/*[local-name()='url']").each do |node|
    loc = node.at_xpath("./*[local-name()='loc']").text.strip
    path = URI::DEFAULT_PARSER.unescape(URI.parse(loc).path)
    relative = path.delete_prefix("#{base}/")
    verification = relative.match?(/\Agoogle[0-9a-f]+\.html\z/i)
    sparse_tag = path.start_with?(tag_prefix) && path != tag_prefix && !eligible_tags.include?(path)
    node.remove if verification || sparse_tag || !seen.add?(loc)
  end
  sitemap.output = xml.to_xml
end
