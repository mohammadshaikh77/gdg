const generator = require('/home/runner/workspace/.config/npm/node_global/lib/node_modules/youtube-po-token-generator');

generator.generate()
  .then(result => {
    process.stdout.write(JSON.stringify(result));
    process.exit(0);
  })
  .catch(err => {
    process.stderr.write(err.message);
    process.exit(1);
  });
