require 'cgi'

source = File.read(ARGV.fetch(0), encoding: 'UTF-8')
body = source.sub(/\A.*?<body[^>]*>/m, '').sub(/<\/body>.*\z/m, '')
body = body.gsub(/<(?:br|\/p|\/h1|\/h2|\/h3|\/li|\/tr|\/pre|\/div)>/i, "\n")
body = body.gsub(/<\/(?:td|th)>/i, '  |  ')
body = body.gsub(/<[^>]+>/m, '')
body = CGI.unescapeHTML(body)
body = body.lines.map(&:strip).reject(&:empty?).join("\n") + "\n"
File.write(ARGV.fetch(1), body, mode: 'w:UTF-8')
