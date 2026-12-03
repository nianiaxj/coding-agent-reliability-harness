"""2D matrix rotation utility."""


def rotate_cw(matrix: list[list[int]]) -> list[list[int]]:
    if not matrix or not matrix[0]:
        return []
    # BUG: rotates counter-clockwise and fails on rectangular matrices
    n = len(matrix)
    return [[matrix[j][n - 1 - i] for j in range(n)] for i in range(n)]
