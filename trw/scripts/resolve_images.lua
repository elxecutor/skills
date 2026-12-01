-- Resolve common local LaTeX graphics paths and omitted image extensions for
-- Pandoc's Word writer. The Python builder supplies newline-separated roots.
local roots = {}
for root in string.gmatch((os.getenv("TRW_IMAGE_DIRS") or "") .. "\n", "([^\n]+)\n") do
  table.insert(roots, root)
end

function Image(image)
  local src = image.src
  if src:match("^%a[%w+.-]*:") then
    return nil
  end
  local search_roots = roots
  if src:sub(1, 1) == "/" then
    search_roots = { "" }
  end
  local extensions = { "", ".pdf", ".png", ".jpg", ".jpeg", ".svg", ".eps" }
  local suffix = src:match("%.([^./]+)$")
  local known = { pdf = true, png = true, jpg = true, jpeg = true, svg = true, eps = true }
  if suffix and known[suffix:lower()] then
    extensions = { "" }
  end
  local matches, seen = {}, {}
  for _, root in ipairs(search_roots) do
    for _, extension in ipairs(extensions) do
      local candidate = root == "" and (src .. extension)
        or pandoc.path.join({ root, src .. extension })
      candidate = pandoc.path.normalize(candidate)
      local file = io.open(candidate, "rb")
      if file then
        file:close()
        if not seen[candidate] then
          seen[candidate] = true
          table.insert(matches, candidate)
        end
      end
    end
  end
  if #matches > 1 then
    error(
      "Ambiguous image '" .. src .. "' has multiple possible files: "
      .. table.concat(matches, ", ")
      .. ". Use an explicit filename and path before Word export.",
      0
    )
  elseif #matches == 1 then
    image.src = matches[1]
    return image
  end
  return nil
end
