## Directory traversal with filters.
##
## Walks the tree iteratively with an explicit stack (depth-first, children in
## sorted order) instead of recursion, so very deep trees cannot overflow the
## call stack and output order is deterministic across runs and platforms.
## Hidden entries and too-deep subtrees are *pruned* - never descended into -
## which is what makes the walk fast on trees containing ``.git`` or
## ``node_modules``.

import std/[os, algorithm, options, strutils]
import glob

type
  EntryKind* = enum ekFile, ekDir
  KindFilter* = enum kfAny, kfFiles, kfDirs

  Entry* = object
    path*: string        ## path as given by the user, joined with child names
    kind*: EntryKind
    size*: int64         ## bytes for files, 0 for directories
    depth*: int          ## 0 for the root's direct children

  WalkOptions* = object
    hidden*: bool                 ## include dotfiles / dot-directories
    maxDepth*: int                ## -1 = unlimited
    namePattern*: string          ## glob on the base name, "" = everything
    ignoreCase*: bool
    exclude*: seq[string]         ## globs on base names to prune entirely
    minSize*, maxSize*: Option[int64]
    kind*: KindFilter

proc defaultWalkOptions*(): WalkOptions =
  WalkOptions(maxDepth: -1, kind: kfAny)

proc isHidden(name: string): bool {.inline.} = name.len > 0 and name[0] == '.'

proc excluded(o: WalkOptions, name: string): bool =
  for pat in o.exclude:
    if globMatch(pat, name, o.ignoreCase): return true
  false

proc accepts*(o: WalkOptions, e: Entry): bool =
  ## Does ``e`` pass the user's output filters? (Pruning is separate.)
  case o.kind
  of kfFiles:
    if e.kind != ekFile: return false
  of kfDirs:
    if e.kind != ekDir: return false
  of kfAny: discard
  if o.namePattern.len > 0 and
      not globMatch(o.namePattern, extractFilename(e.path), o.ignoreCase):
    return false
  if e.kind == ekFile:
    if o.minSize.isSome and e.size < o.minSize.get: return false
    if o.maxSize.isSome and e.size > o.maxSize.get: return false
  elif o.minSize.isSome or o.maxSize.isSome:
    return false   # size filters only make sense for files
  true

proc children(dir: string, depth: int): seq[Entry] =
  for kind, rawPath in walkDir(dir, relative = false, checkDir = false):
    # walkDir(".") yields "./x" but joinPath normalises deeper levels to
    # "x/y"; strip the prefix so every level is printed the same way
    let path = if rawPath.startsWith("." & DirSep): rawPath[2 .. ^1] else: rawPath
    case kind
    of pcFile:
      var size = 0'i64
      try: size = getFileSize(path)
      except OSError: continue          # vanished or unreadable: skip
      result.add Entry(path: path, kind: ekFile, size: size, depth: depth)
    of pcDir:
      result.add Entry(path: path, kind: ekDir, depth: depth)
    of pcLinkToFile, pcLinkToDir:
      discard                           # never follow symlinks: avoids cycles
  result.sort(proc (a, b: Entry): int = cmp(a.path, b.path))

iterator walk*(root: string, o = defaultWalkOptions()): Entry =
  ## Yields every entry under ``root`` that passes the filters. If ``root``
  ## is a regular file it is yielded on its own.
  if fileExists(root):
    let e = Entry(path: root, kind: ekFile, size: getFileSize(root), depth: 0)
    if o.accepts(e): yield e
  elif dirExists(root):
    # Stack holds entries still to visit. Children are pushed in reverse so
    # that popping gives them back in sorted order (pre-order DFS).
    var stack = children(root, 0)
    stack.reverse()
    while stack.len > 0:
      let e = stack.pop()
      let name = extractFilename(e.path)
      if (not o.hidden and isHidden(name)) or o.excluded(name):
        continue
      if o.accepts(e): yield e
      if e.kind == ekDir and (o.maxDepth < 0 or e.depth < o.maxDepth):
        var kids: seq[Entry]
        try: kids = children(e.path, e.depth + 1)
        except OSError: continue        # permission denied etc.
        for i in countdown(kids.high, 0): stack.add kids[i]
  else:
    raise newException(IOError, "no such file or directory: " & root)

proc collectFiles*(roots: seq[string], o: WalkOptions): seq[Entry] =
  ## Convenience: all files under several roots, forcing ``kind = kfFiles``.
  var opts = o
  opts.kind = kfFiles
  for r in roots:
    for e in walk(r, opts): result.add e
