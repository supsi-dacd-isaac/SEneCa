-- La pagina di ingresso del sito è sostituita dal frontespizio nel PDF.
function Header(h)
  if h.identifier == "presentazione" then return {} end
end
