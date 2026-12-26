/**
 * Cards in columns of about the same height. The order stays: down the first column, then the next one.
 */

/**
 * Divides the weights into at most `count` groups without changing the order, so that the largest sum is as small as
 * possible. No group is empty.
 *
 * @returns {number[]} index of the first entry of every group
 */
export function splitColumns(weights, count) {
    const total = weights.length;
    const columns = Math.min(count, total);
    const sum = [0];
    weights.forEach(weight => sum.push(sum.at(-1) + weight));
    // best[k][i]: largest column, if the first i entries are in k columns
    const best = [[0]];
    const start = [];
    for (let k = 1; k <= columns; k++) {
        best[k] = [];
        start[k] = [];
        for (let i = k; i <= total; i++) {
            best[k][i] = Infinity;
            for (let j = k - 1; j < i; j++) {
                const height = Math.max(best[k - 1][j] ?? Infinity, sum[i] - sum[j]);
                if (height < best[k][i]) {
                    best[k][i] = height;
                    start[k][i] = j;
                }
            }
        }
    }
    const result = [];
    for (let k = columns, i = total; k > 0; k--) {
        i = start[k][i];
        result.unshift(i);
    }
    return result;
}
