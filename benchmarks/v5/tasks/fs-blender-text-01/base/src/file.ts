import * as fs from 'fs';

export function readTextFile(path: string) {
    return new Promise<string>((resolve, reject) => {
        fs.readFile(path, 'utf8', (err, data) => {
            if (err !== null) {
                reject(new Error(`Could not read the file: ${path}`));
            }
            else {
                resolve(data);
            }
        });
    });
}
