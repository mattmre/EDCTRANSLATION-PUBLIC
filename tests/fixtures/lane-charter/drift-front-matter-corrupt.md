# Lane charter -- planted-drift: no front matter

This file is markdown but does NOT begin with the `---\n...\n---\n` YAML
front-matter block. R62a must FAIL with the `is missing the YAML front-matter
block` error message rather than crashing with a YAML parse error. The
mechanically-checked surface of the charter is the front matter; without it
R62 cannot validate any of the load-bearing facts.
