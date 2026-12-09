#import "frontmatter.typ": orcidLogo, loadFrontmatter

#let template(
  // The paper's title.
  title: "Paper Title",
  subtitle: none,

  // An array of authors. For each author you can specify a name, orcid, and affiliations.
  // affiliations should be content, e.g. "1", which is shown in superscript and should match the affiliations list.
  // Everything but but the name is optional.
  authors: (),
  // This is the affiliations list. Include an id and `name` in each affiliation. These are shown below the authors.
  affiliations: (),
  // The paper's abstract. Can be omitted if you don't have one.
  abstract: none,
  // The short-title is shown in the running header
  short-title: none,
  // The short-citation is shown in the running header, if set to auto it will show the author(s) and the year in APA format.
  short-citation: auto,
  // The venue is show in the footer
  venue: none,
  // An image path that is shown in the top right of the page. Can also be content.
  logo: none,
  // A DOI link, shown in the header on the first page. Should be just the DOI, e.g. `10.10123/123456` ,not a URL
  doi: none,
  heading-numbering: "1.a.i",
  // Show an Open Access badge on the first page, and support open science, default is true, because that is what the default should be.
  open-access: true,
  // A list of keywords to display after the abstract
  keywords: (),
  // The "kind" of the content, e.g. "Original Research", this is shown as the title of the margin content on the first page.
  kind: none,
  // Content to put on the margin of the first page
  // Should be a list of dicts with `title` and `content`
  margin: (),
  paper-size: "us-letter",
  // A color for the theme of the document
  theme: blue.darken(30%),
  // Date published, for example, when you publish your preprint to an archive server.
  // To hide the date, set this to `none`. You can also supply a list of dicts with `title` and `date`.
  date: datetime.today(),
  // Feel free to change this, the font applies to the whole document
  font-face: none,
  // The path to a bibliography file if you want to cite some external works.
  bibliography-file: none,
  bibliography-style: "apa",
  // Put the last chapter after the references, as an appendix with A.1, A.2 numbering.
  appendix: false,
  // The paper's content.
  body
) = {
  let spacer = text(fill: gray)[#h(8pt) | #h(8pt)]

  let dates;
  if (type(date) == datetime) {
    dates = ((title: "Published", date: date),)
  } else if (type(date) == dictionary) {
    dates = (date,)
  } else {
    dates = date
  }
  date = dates.at(0).date

  // Create a short-citation, e.g. Cockett et al., 2023
  let year = if (date != none) { ", " + date.display("[year]") }
  if (short-citation == auto and authors.len() == 1) {
    short-citation = authors.at(0).name.split(" ").last() + year
  } else if (short-citation == auto and authors.len() == 2) {
    short-citation = authors.at(0).name.split(" ").last() + " & " + authors.at(1).name.split(" ").last() + year
  } else if (short-citation == auto and authors.len() > 2) {
    short-citation = authors.at(0).name.split(" ").last() + " " + emph("et al.") + year
  } else if (short-citation == auto) {
    short-citation = none
  }

  // Set document metadata.
  set document(title: title, author: authors.map(author => author.name))

  // Page labels of this paper -> chapter titles, so that links like [Section 4](#digital-twin)
  // jump to the chapter inside the PDF.
  let chapter-headings = (
    introduction: [Introduction],
    model: [Data and model],
    simulation: [Simulation],
    digital-twin: [Digital twin],
    results: [Results],
    validation: [Validation],
    conclusion: [Conclusion],
    appendix: [Appendix: how the model calculates],
  )
  // Undo URI escaping and resolve web routes to chapters in this PDF.
  show link: it => context {
    let destination = it.dest
    if type(destination) == str {
      destination = destination.replace("\\_", "_").replace("\\&", "&")
      if destination.starts-with("/") {
        let title = chapter-headings.at(destination.slice(1), default: none)
        if title != none {
          let matches = query(heading).filter(h => h.body == title)
          destination = if matches.len() == 1 {
            matches.first().location()
          } else {
            "https://github.com/Nouzl0/ENC-MS-Project/blob/main/docs" + destination + ".md"
          }
        }
      }
    }
    text(fill: theme, if destination == it.dest { it } else {
      link(destination, it.body)
    })
  }
  show ref: it => [#text(fill: theme)[#it]]

  set page(
    paper-size,
    margin: (left: 25%),
    header: context {
      let loc = here()
      if(loc.page() == 1) {
        let headers = (
          if (open-access) {smallcaps[Open Access]},
          if (doi != none) { link("https://doi.org/" + doi, "https://doi.org/" + doi)}
        )
        return align(left, text(size: 8pt, fill: gray, headers.filter(header => header != none).join(spacer)))
      } else {
        return align(right, text(size: 8pt, fill: gray.darken(50%),
          (short-title, short-citation).join(spacer)
        ))
      }
    },
    footer: block(
      width: 100%,
      stroke: (top: 1pt + gray),
      inset: (top: 8pt, right: 2pt),
      context [
        #grid(columns: (75%, 25%),
          align(left, text(size: 9pt, fill: gray.darken(50%),
              (
                if(venue != none) {emph(venue)},
                if(date != none) {date.display("[day padding:none] [month repr:long] [year]")}
              ).filter(t => t != none).join(spacer)
          )),
          align(right)[
            #text(
              size: 9pt, fill: gray.darken(50%)
            )[
              #counter(page).display() of #counter(page).final().first()
            ]
          ]
        )
      ]
    )
  )

  // Set the body font.
  if (font-face != none) {
    set text(font: font-face, size: 10pt, lang: "en", hyphenate: true)
  } else {
    set text(size: 10pt, lang: "en", hyphenate: true)
  }
  // Code blocks: monospace, shaded box with a theme-coloured left rule.
  show raw: set text(font: ("DejaVu Sans Mono", "Consolas", "Liberation Mono", "Courier New"), size: 8pt)
  show raw.where(block: true): set text(size: 7.5pt)
  show raw.where(block: true): it => block(
    width: 100%,
    fill: luma(246),
    stroke: (left: 2pt + theme, rest: 0.5pt + luma(215)),
    inset: (x: 9pt, y: 7pt),
    radius: 2pt,
    breakable: true,
    it,
  )

  // Figures and tables float to the top or bottom of the nearest page with room, as in LaTeX.
  // A floating figure is never split, so its caption always stays with it, and the text fills
  // the page instead of leaving a gap before a large figure.
  set figure(placement: auto)

  // Configure equation numbering and spacing.
  set math.equation(numbering: "(1)")
  show math.equation: set block(spacing: 1em)

  // Configure lists.
  set enum(indent: 10pt, body-indent: 9pt)
  set list(indent: 10pt, body-indent: 9pt)

  // Configure headings.
  set heading(numbering: heading-numbering)
  show heading: it => block(sticky: true, width: 100%, context {
    let loc = here()
    // Find out the final number of the heading counter.
    let levels = counter(heading).at(loc)
    set text(10pt, weight: 400)
    if it.level == 1 [
      // First-level headings are centered smallcaps.
      // We don't want to number of the acknowledgment section.
      #let is-ack = it.body in ([Acknowledgment], [Acknowledgement])
      // #set align(center)
      #set text(if is-ack { 10pt } else { 12pt })
      #show: smallcaps
      #v(20pt, weak: true)
      #let num = if it.numbering != none and not is-ack { numbering(it.numbering, ..levels) }
      #if num != none {
        num
        [.]
        h(7pt, weak: true)
      }
      #it.body
      #v(13.75pt, weak: true)
    ] else if it.level == 2 [
      // Second-level headings are run-ins.
      #set par(first-line-indent: 0pt)
      #set text(style: "italic")
      #v(10pt, weak: true)
      #let num = if it.numbering != none { numbering(it.numbering, ..levels) }
      #if num != none {
        num
        [.]
        h(7pt, weak: true)
      }
      #it.body
      #v(10pt, weak: true)
    ] else [
      // Third level headings are run-ins too, but different.
      #if it.level == 3 and it.numbering != none {
        numbering(it.numbering, ..levels)
        [. ]
      }
      _#(it.body):_
    ]
  })


  if (logo != none) {
    place(
      top,
      dx: -33%,
      float: false,
      box(
        width: 27%,
        {
          if (type(logo) == content) {
            logo
          } else {
            image(logo, width: 100%)
          }
        },
      ),
    )
  }


  // Title and subtitle
  box(inset: (bottom: 2pt), width: 100%, text(17pt, weight: "bold", fill: theme, title))
  if subtitle != none {
    parbreak()
    box(width: 100%, text(14pt, fill: gray.darken(30%), subtitle))
  }
  // Authors and affiliations
  if authors.len() > 0 {
    box(inset: (y: 10pt), {
      authors.map(author => {
        text(11pt, weight: "semibold", author.name)
        h(1pt)
        if "affiliations" in author {
          super(author.affiliations)
        }
        if "orcid" in author {
          orcidLogo(orcid: author.orcid)
        }
      }).join(", ", last: ", and ")
    })
  }
  if affiliations.len() > 0 {
    linebreak()
    box(inset: (bottom: 10pt), {
      affiliations.map(affiliation => {
        super(affiliation.id)
        h(2pt)
        affiliation.name
      }).join(", ")
    })
  }


  place(
    left + bottom,
    dx: -33%,
    dy: -10pt,
    box(width: 27%, {
      if (kind != none) {
        show par: set par(spacing: 0em)
        text(11pt, fill: theme, weight: "semibold", smallcaps(kind))
        parbreak()
      }
      if (dates != none) {
        let formatted-dates

        grid(columns: (40%, 60%), gutter: 7pt,
          ..dates.zip(range(dates.len())).map((formatted-dates) => {
            let d = formatted-dates.at(0);
            let i = formatted-dates.at(1);
            let weight = "light"
            if (i == 0) {
              weight = "bold"
            }
            return (
              text(size: 7pt, fill: theme, weight: weight, d.title),
              text(size: 7pt, d.date.display("[day padding:none] [month repr:short] [year]"))
            )
          }).flatten()
        )
      }
      v(2em)
      grid(columns: 1, gutter: 2em, ..margin.map(side => {
        text(size: 7pt, {
          if ("title" in side) {
            text(fill: theme, weight: "bold", side.title)
            [\ ]
          }
          set enum(indent: 0.1em, body-indent: 0.25em)
          set list(indent: 0.1em, body-indent: 0.25em)
          side.content
        })
      }))
    }),
  )


  let abstracts
  if (type(abstract) == content or type(abstract) == str) {
    abstracts = ((title: "Abstract", content: abstract),)
  } else {
    abstracts = abstract
  }

if (abstracts != none and abstracts.len() > 0) {
    box(inset: (top: 16pt, bottom: 16pt), width: 100%, stroke: (top: 1pt + gray, bottom: 1pt + gray), {
      abstracts.map(abs => {
        set par(justify: true)
        text(fill: theme, weight: "semibold", size: 9pt, abs.title)
        parbreak()
        abs.content
      }).join(parbreak())
    })
  }
  if (keywords.len() > 0) {
    text(size: 9pt, {
      text(fill: theme, weight: "semibold", "Keywords")
      h(8pt)
      keywords.join(", ")
    })
  }
  v(10pt)

  show par: set par(spacing: 1.5em)

  // MyST joins the chapters with page breaks. The first chapter (the introduction)
  // goes on the title page, in its narrow column under the abstract; after it the
  // page breaks once and the rest of the paper is full width. The introduction must
  // fit on the title page: Typst cannot change the margin in the middle of a page.
  let kids = if body.has("children") { body.children } else { (body,) }
  let cuts = range(kids.len()).filter(i => kids.at(i).func() == pagebreak)
  let first = if cuts.len() == 0 { [] } else { kids.slice(0, cuts.first()).join() }
  let start = if cuts.len() == 0 { 0 } else { cuts.first() + 1 }
  // With `appendix`, the last chapter is held back and placed after the references.
  let has-appendix = appendix and cuts.len() > 1
  let stop = if has-appendix { cuts.last() } else { kids.len() }
  let rest = kids.slice(start, stop).join()
  let appendix-body = if has-appendix { kids.slice(cuts.last() + 1).join() }

  first
  pagebreak()
  set page(margin: auto)

  {
    // Later chapter breaks flow continuously instead of starting new pages.
    show pagebreak: it => v(1.5em, weak: true)
    // Display the rest of the paper.
    rest
  }

  if (bibliography-file != none) {
    show bibliography: set text(8pt)
    bibliography(bibliography-file, title: text(10pt, "References"), style: bibliography-style)
  }

  if has-appendix {
    pagebreak()
    // The appendix title is not numbered; its sections are A.1, A.2, ...
    counter(heading).update(0)
    set heading(numbering: (..n) => if n.pos().len() > 1 { numbering("A.1", ..n.pos()) })
    // No page limit here, so the appendix table stays where the text introduces it.
    set figure(placement: none)
    appendix-body
  }
}
