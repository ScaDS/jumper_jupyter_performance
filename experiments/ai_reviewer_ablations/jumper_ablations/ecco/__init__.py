"""ECCO's code-editing test split, turned into usecases one pair at a time.

ECCO pairs a slow accepted submission with a fast one to the same problem and
measures them on the problem's own tests, which run in milliseconds. The
reviewer reads telemetry that a payload running for milliseconds never
produces, so every pair here runs on inputs scaled until its slow program
takes ten to twenty seconds - and that is the one thing that cannot be done
generically. An input has to satisfy constraints stated in prose ("the graph
is a tree", "all values are distinct"), so every problem has its own
generator (``generators/``), written from its statement.

Everything else is a procedure, ``cli.build_ecco``:

1. ``download`` - the dataset at one pinned revision (``dataset``);
2. ``calibrate`` - per pair: wrap the slow program into a cell, check it and
   the fast one on the problem's public tests, find the generator step and
   the number of inputs that put the slow program in the window, and check
   that slow and fast agree there; per problem and step: check the inputs
   against a sample of accepted CodeNet submissions (``calibrate``);
3. ``assemble`` - a notebook, a manifest and the fast program per included
   pair, a table of every pair with the reason it was left out, and the
   suite (``assemble``).
"""
