# frozen_string_literal: true
require 'anystyle'
require 'benchmark'
require 'json'

mode, input_path = ARGV
raise ArgumentError, 'usage: ruby bibliografia_anystyle_probe.rb MODE INPUT' unless mode && input_path

if mode == 'find'
  finder_seconds = Benchmark.realtime { @documents = AnyStyle.find(input_path) }
  parsing_seconds = 0.0
  references = @documents.flatten.map do |raw|
    normalized_input = raw.to_s.gsub(/\s+/, ' ').strip
    parsed = nil
    parsing_seconds += Benchmark.realtime { parsed = AnyStyle.parse(normalized_input).first || {} }
    { 'raw_text' => raw, 'parsed' => parsed }
  end
elsif mode == 'parse_segments'
  segments = JSON.parse(File.read(input_path, encoding: 'utf-8'))
  finder_seconds = 0.0
  parsing_seconds = Benchmark.realtime do
    @references = segments.map do |raw|
      normalized_input = raw.to_s.gsub(/\s+/, ' ').strip
      parsed = AnyStyle.parse(normalized_input).first || {}
      { 'raw_text' => raw, 'parsed' => parsed }
    end
  end
  references = @references
  @documents = []
else
  raise ArgumentError, "unknown mode: #{mode}"
end

puts JSON.generate({
  'mode' => mode,
  'anystyle_version' => Gem.loaded_specs.fetch('anystyle').version.to_s,
  'documents_found' => @documents.length,
  'reference_count' => references.length,
  'finder_seconds' => finder_seconds,
  'candidate_parsing_seconds' => parsing_seconds,
  'elapsed_seconds' => finder_seconds + parsing_seconds,
  'runtime_gems' => Gem.loaded_specs.values.sort_by(&:name).map do |spec|
    { 'name' => spec.name, 'version' => spec.version.to_s, 'license' => spec.license }
  end,
  'references' => references
})
