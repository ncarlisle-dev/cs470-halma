from typing import Final
from enum import Enum
from collections import deque

import tkinter as tk
from tkinter import messagebox
import sys

import time
import threading

class HalmaColor(Enum):
    RED   = "red"
    GREEN = "green"

class HalmaBoardSize(Enum):
    SMALL  = (8,  [4, 3, 2, 1])
    MEDIUM = (10, [5, 4, 3, 2, 1])
    LARGE  = (16, [5, 5, 4, 3, 2])

    def __init__(self, board_width: int, initial_num_pieces_per_row: list[int]):
        self.board_width:                Final[int]       = board_width
        self.initial_num_pieces_per_row: Final[list[int]] = (
            initial_num_pieces_per_row
        )

class HalmaPiece:
    def __init__(self, color: HalmaColor, space: HalmaBoardSpace, curr_score: float):
        self.color:      Final[HalmaColor] = color
        self.space:      HalmaBoardSpace   = space
        self.tk_id:      int               = -1
        self.curr_score: float             = curr_score

class HalmaBoardSpace:
    def __init__(
        self,
        row_index: int,
        col_index: int,
        default_color: str,
    ) -> None:
        assert row_index >= 0, "Row index must be >= 0"
        assert col_index >= 0, "Column index must be >= 0"

        self.default_color: str               = default_color
        self.row_index:     Final[int]        = row_index
        self.col_index:     Final[int]        = col_index
        self.tk_id:         int               = -1
        self.piece:         HalmaPiece | None = None

class HalmaBoard:
    def __init__(self, size: HalmaBoardSize, turn_time: int, use_ai: bool, use_alpha_beta: bool) -> None:
        assert turn_time > 0

        self._size: Final[HalmaBoardSize]              = size
        self._grid: Final[list[list[HalmaBoardSpace]]] = [
            [
                HalmaBoardSpace(
                    row_index,
                    col_index,
                    "white"
                ) for col_index in range(size.board_width)
            ] for row_index in range(size.board_width)
        ]
        self.selected_space:    HalmaBoardSpace | None = None
        self.possible_move_ids: list[int] | None       = None
        self.curr_turn:         HalmaColor             = HalmaColor.GREEN
        self.turn_time:         Final[int]             = turn_time
        self.turn_time_left:    float                  = float(turn_time)

        self.tk_root:     tk.Tk | None     = None
        self.tk_canvas:   tk.Canvas | None = None
        self.turn_label:  tk.Label | None = None
        self.timer_label: tk.Label | None = None

        self.timer_job:         str | None = None
        self.last_timer_update: float      = 0.0

        self.game_over: bool = False

        self.use_ai:         Final[bool] = use_ai
        self.use_alpha_beta: Final[bool] = use_alpha_beta

        self.box_width: int = 0
        self.piece_radius: int = 0

        # setup grid
        for camp_space in self._get_camp_spaces(HalmaColor.RED):
            camp_space.piece = HalmaPiece(
                HalmaColor.RED,
                camp_space,
                self._get_score(HalmaColor.RED, camp_space)
            )

            camp_space.default_color = "#cfa1a1"

        for camp_space in self._get_camp_spaces(HalmaColor.GREEN):
            camp_space.piece = HalmaPiece(
                HalmaColor.GREEN,
                camp_space,
                self._get_score(HalmaColor.GREEN, camp_space)
            )

            camp_space.default_color = "#a8bfa3"

    def _get_camp_spaces(self, color: HalmaColor) -> list[HalmaBoardSpace]:
        camp_spaces: list[HalmaBoardSpace] = []

        if color == HalmaColor.RED:
            for row_index in range(len(self._size.initial_num_pieces_per_row)):
                for col_index in range(self._size.initial_num_pieces_per_row[row_index]):
                    camp_spaces.append(self._grid[row_index][col_index])
        else:
            for row_index in range(len(self._size.initial_num_pieces_per_row)):
                num_pieces_in_row = self._size.initial_num_pieces_per_row[row_index]
                reflected_row = self._size.board_width - row_index - 1

                for col_index in range(num_pieces_in_row):
                    reflected_col = self._size.board_width - col_index - 1
                    camp_spaces.append(self._grid[reflected_row][reflected_col])

        return camp_spaces

    def print(self) -> None:
        for row in self._grid:
            for cell in row:
                if cell.piece is None:
                    print("* ", end = "")
                else:
                    print(f"{cell.piece.color.value[0]} ", end = "")
            print()

    @property
    def width(self) -> int:
        return self._size.board_width

    def display(self) -> None:
        # setup
        win_width:         Final[int] = 800
        win_height:        Final[int] = 1000
        win_padding:       Final[int] = 25
        canvas_width:      Final[int] = win_width - win_padding * 2

        self.box_width    = round(canvas_width / self._size.board_width)
        self.piece_radius = round(self.box_width / 3)

        # create root
        self.tk_root = tk.Tk()
        self.tk_root.title("Halma Board")
        self.tk_root.geometry(f"{win_width}x{win_height}")

        tk_status_frame = tk.Frame(self.tk_root)
        tk_status_frame.pack(fill="x")

        # create status bar
        self.turn_label = tk.Label(
            tk_status_frame,
            text=f"Current turn: {self.curr_turn.value.capitalize()}",
            padx=10,
            pady=5,
            relief="solid"
        )
        self.turn_label.grid(row=0, column=0, padx=5, pady=10)

        self.timer_label = tk.Label(
            tk_status_frame,
            text=f"Time remaining: {self.turn_time_left:.1f}s",
            padx=10,
            pady=5,
            relief="solid"
        )
        self.timer_label.grid(row=0, column=1, padx=5, pady=10)

        # create canvas
        self.tk_canvas = tk.Canvas(
            self.tk_root,
            width               = win_width,
            height              = win_width,
            bg                  = "white",
            highlightthickness  = 1,
            highlightbackground = "black"
        )

        self.tk_canvas.pack(padx=win_padding, pady=win_padding)

        # create board
        tag_index: int = 0
        for row_index in range(self.width):
            for col_index in range(self.width):
                board_space = self._grid[row_index][col_index]
                
                top_left_x = self.box_width * col_index
                top_left_y = self.box_width * row_index
                board_space.tk_id = (
                    self.tk_canvas.create_rectangle(
                        top_left_x,
                        top_left_y,
                        top_left_x + self.box_width,
                        top_left_y + self.box_width,
                        fill    = board_space.default_color,
                        outline = "grey",
                        width   = 2,
                    )
                )

                if board_space.piece is None:
                    continue

                oval_tag = f"piece{tag_index}"
                tag_index += 1

                oval_id = self.tk_canvas.create_oval(
                    top_left_x + (self.box_width / 2 - self.piece_radius),
                    top_left_y + (self.box_width / 2 - self.piece_radius),
                    top_left_x + (self.box_width / 2 + self.piece_radius),
                    top_left_y + (self.box_width / 2 + self.piece_radius),
                    fill    = board_space.piece.color.value,
                    outline = "black",
                    width   = 2,
                    tags    = oval_tag,
                )

                board_space.piece.tk_id = oval_id

                # bind on click functions
                def select_piece_handler(event: tk.Event, piece = board_space.piece):
                    if piece.color != self.curr_turn:
                        return

                    if self.use_ai and self.curr_turn == HalmaColor.RED:
                        return

                    # handle selection
                    assert self.tk_canvas is not None
                    self._hide_possible_moves()

                    if self.selected_space is not None:
                        self.tk_canvas.itemconfig(
                            self.selected_space.tk_id,
                            fill = self.selected_space.default_color,
                        )

                    if self.selected_space == piece.space:
                        self.selected_space = None
                        return

                    self.tk_canvas.itemconfig(piece.space.tk_id, fill = "yellow")
                    self.selected_space = piece.space

                    # show possible moves
                    possible_moves = self._get_possible_moves(piece)
                    self.possible_move_ids = []
                    for space_index in range(len(possible_moves)):
                        space = possible_moves[space_index]
                        move_tag = f"move{space_index}"
                        top_left_x = space.col_index * self.box_width
                        top_left_y = space.row_index * self.box_width
                        possible_move_id = self.tk_canvas.create_oval(
                            top_left_x + (self.box_width / 2 - self.piece_radius),
                            top_left_y + (self.box_width / 2 - self.piece_radius),
                            top_left_x + (self.box_width / 2 + self.piece_radius),
                            top_left_y + (self.box_width / 2 + self.piece_radius),
                            fill    = "lightgrey",
                            outline = "grey",
                            tags    = move_tag,
                        )
                        self.possible_move_ids.append(possible_move_id)
                        
                        def select_move_handler(
                            event,
                            moved_to_space = space,
                            moved_piece = piece,
                        ):
                            self._move_piece(
                                moved_piece,
                                moved_to_space,
                            )
                            self._hide_possible_moves()
                            self.tk_canvas.itemconfig(
                                self.selected_space.tk_id,
                                fill = self.selected_space.default_color,
                            )
                            self.selected_space = None

                            # change turn
                            self.curr_turn = (
                                HalmaColor.RED
                                if self.curr_turn == HalmaColor.GREEN
                                else HalmaColor.GREEN
                            )

                            # reset timer
                            self.turn_time_left = float(self.turn_time)
                            self.last_timer_update = time.monotonic()

                            # update status bar
                            self._update_display()

                            # check for win
                            self._check_for_win(self.tk_root)

                            # execute AI turn, if applicable
                            if self.use_ai and self.curr_turn == HalmaColor.RED:
                                threading.Thread(
                                    target=self._execute_ai_turn,
                                    daemon=True
                                ).start()

                        # bind the select move handler
                        self.tk_canvas.tag_bind(
                            move_tag,
                            "<Button-1>",
                            select_move_handler
                        )

                # bind the select piece handler
                self.tk_canvas.tag_bind(oval_tag, "<Button-1>", select_piece_handler)

        # begin the display loop
        self.last_timer_update = time.monotonic()
        self.timer_job = self.tk_root.after(100, self._update_timer)
        self.tk_root.mainloop()

    def _update_display(self) -> None:
        if self.turn_label is not None:
            self.turn_label.config(
                text=f"Current turn: {self.curr_turn.value.capitalize()}"
            )

        if self.timer_label is not None:
            self.timer_label.config(
                text=f"Time remaining: {self.turn_time_left:.1f}s"
            )

    def _update_timer(self) -> None:
        if self.game_over:
            return
        
        assert self.tk_root is not None

        current_time = time.monotonic()
        elapsed_time = current_time - self.last_timer_update

        self.turn_time_left -= elapsed_time
        self.last_timer_update = current_time

        if self.turn_time_left <= 0:
            self.turn_time_left = 0

            losing_player = self.curr_turn.value.capitalize()
            winning_player = (
                HalmaColor.RED.value.capitalize()
                if self.curr_turn == HalmaColor.GREEN
                else HalmaColor.GREEN.value.capitalize()
            )

            self._update_display()
            self._end_game(
                f"{losing_player} ran out of time!\n{winning_player} wins!"
            )
            return

        self._update_display()

        # update every 100 milliseconds
        self.timer_job = self.tk_root.after(100, self._update_timer)

    def _end_game(self, message: str) -> None:
        if self.game_over:
            return

        self.game_over = True
        assert self.tk_root is not None

        if self.timer_job is not None:
            self.tk_root.after_cancel(self.timer_job)
            self.timer_job = None

        messagebox.showinfo("Game Over", message)
        self.tk_root.destroy()

    def _check_for_win(self, tk_root) -> None:
        green_spaces = self._get_camp_spaces(HalmaColor.GREEN)
        red_spaces = self._get_camp_spaces(HalmaColor.RED)

        def is_red_win() -> bool:
            for green_space in green_spaces:
                if green_space.piece == None or green_space.piece.color == HalmaColor.GREEN:
                    return False
            return True

        def is_green_win() -> bool:
            for red_space in red_spaces:
                if red_space.piece == None or red_space.piece.color == HalmaColor.RED:
                    return False
            return True

        if is_green_win():
            self._end_game("Green wins!")
        elif is_red_win():
            self._end_game("Red wins!")

    def _get_score(self, piece_color: HalmaColor, space: HalmaBoardSpace) -> float:
        enemy_camp_spaces: list[HalmaBoardSpace] = []

        # find nearest enemy camp square
        if piece_color == HalmaColor.RED:
            enemy_camp_spaces = self._get_camp_spaces(HalmaColor.GREEN)
        else:
            enemy_camp_spaces = self._get_camp_spaces(HalmaColor.RED)

        if space in enemy_camp_spaces:
            return 1
        
        shortest_distance: float = -1
        for enemy_camp_space in enemy_camp_spaces:
            distance = ((enemy_camp_space.col_index - space.col_index)**2 + (enemy_camp_space.row_index - space.row_index)**2)**0.5
            if shortest_distance < 0 or distance < shortest_distance:
                shortest_distance = distance

        return 1 / (shortest_distance + 0.5)

    def _get_utility(self, player: HalmaColor) -> float:
        utility = 0.0

        for row in self._grid:
            for space in row:
                if space.piece is None:
                    continue

                piece = space.piece
                score = self._get_score(piece.color, space)

                if piece.color == player:
                    utility += score
                else:
                    utility -= score

        return utility

    def _min_max(
        self,
        depth: int,
        maximizing_player: bool,
        player: HalmaColor,
        stats: dict[str, int]
    ) -> tuple[float, tuple[HalmaPiece, HalmaBoardSpace] | None]:

        stats["boards_examined"] += 1

        opponent = (
            HalmaColor.RED
            if player == HalmaColor.GREEN
            else HalmaColor.GREEN
        )

        if depth == 0:
            return self._get_utility(player), None

        current_player = player if maximizing_player else opponent

        moves = self._get_all_possible_moves(current_player)

        if not moves:
            return self._get_utility(player), None

        best_move = None

        if maximizing_player:
            max_eval = float("-inf")

            for piece, destination in moves:
                original_space = piece.space

                self._simulate_move(piece, destination)
                stats["plies_traversed"] += 1

                evaluation, _ = self._min_max(
                    depth - 1,
                    False,
                    player,
                    stats
                )

                self._undo_simulated_move(piece, original_space, destination)

                if evaluation > max_eval:
                    max_eval = evaluation
                    best_move = (piece, destination)

            return max_eval, best_move

        else:
            min_eval = float("inf")

            for piece, destination in moves:
                original_space = piece.space

                self._simulate_move(piece, destination)
                stats["plies_traversed"] += 1

                evaluation, _ = self._min_max(
                    depth - 1,
                    True,
                    player,
                    stats
                )

                self._undo_simulated_move(piece, original_space, destination)

                if evaluation < min_eval:
                    min_eval = evaluation
                    best_move = (piece, destination)

            return min_eval, best_move

    def _alpha_beta(
        self,
        depth: int,
        alpha: float,
        beta: float,
        maximizing_player: bool,
        player: HalmaColor,
        stats: dict[str, int]
    ) -> tuple[float, tuple[HalmaPiece, HalmaBoardSpace] | None]:

        stats["boards_examined"] += 1

        opponent = (
            HalmaColor.RED
            if player == HalmaColor.GREEN
            else HalmaColor.GREEN
        )

        if depth == 0:
            return self._get_utility(player), None

        current_player = player if maximizing_player else opponent

        moves = self._get_all_possible_moves(current_player)

        if not moves:
            return self._get_utility(player), None

        best_move = None

        if maximizing_player:
            max_eval = float("-inf")

            for piece, destination in moves:
                original_space = piece.space

                self._simulate_move(piece, destination)
                stats["plies_traversed"] += 1

                evaluation, _ = self._alpha_beta(
                    depth - 1,
                    alpha,
                    beta,
                    False,
                    player,
                    stats
                )

                self._undo_simulated_move(piece, original_space, destination)

                if evaluation > max_eval:
                    max_eval = evaluation
                    best_move = (piece, destination)

                alpha = max(alpha, evaluation)

                if beta <= alpha:
                    break

            return max_eval, best_move

        else:
            min_eval = float("inf")

            for piece, destination in moves:
                original_space = piece.space

                self._simulate_move(piece, destination)
                stats["plies_traversed"] += 1

                evaluation, _ = self._alpha_beta(
                    depth - 1,
                    alpha,
                    beta,
                    True,
                    player,
                    stats
                )

                self._undo_simulated_move(piece, original_space, destination)

                if evaluation < min_eval:
                    min_eval = evaluation
                    best_move = (piece, destination)

                beta = min(beta, evaluation)

                if beta <= alpha:
                    break

            return min_eval, best_move

    def _get_best_move(
        self,
        player: HalmaColor,
        depth: int = 4
    ) -> tuple[HalmaPiece, HalmaBoardSpace] | None:

        stats = {
            "plies_traversed": 0,
            "boards_examined": 0
        }

        start_time = time.perf_counter()

        if self.use_alpha_beta:
            utility_score, best_move = self._alpha_beta(
                depth=depth,
                alpha=float("-inf"),
                beta=float("inf"),
                maximizing_player=True,
                player=player,
                stats=stats
            )
        else:
            utility_score, best_move = self._min_max(
                depth=depth,
                maximizing_player=True,
                player=player,
                stats=stats
            )

        end_time = time.perf_counter()
        runtime = end_time - start_time

        print(f"Found move after {runtime:.6f} seconds.")
        print(f"Utility score: {utility_score:.6f}")
        print(f"Search depth: {depth}")
        print(f"Plies traversed: {stats['plies_traversed']:,}")
        print(f"Boards examined: {stats['boards_examined']:,}")
        print()

        return best_move

    def _get_possible_moves(self, piece: HalmaPiece) -> list[HalmaBoardSpace]:
        possible_moves: list[HalmaBoardSpace] = []
        jump_queue: Final[deque[HalmaBoardSpace]] = deque()

        # adjacent squares
        piece_row_index = piece.space.row_index
        piece_col_index = piece.space.col_index
        for delta_row in [-1, 0, 1]:
            new_row_index = piece_row_index + delta_row
            if new_row_index >= self.width or new_row_index < 0:
                continue

            for delta_col in [-1, 0, 1]:
                new_col_index = piece_col_index + delta_col
                if delta_row == 0 and delta_col == 0:
                    continue
                if new_col_index >= self.width or new_col_index < 0:
                    continue

                space = self._grid[new_row_index][new_col_index]
                if space.piece is None:
                    possible_moves.append(space)
                    continue

                jump_row_index = new_row_index + delta_row
                jump_col_index = new_col_index + delta_col
                if (
                    jump_row_index < 0 
                    or jump_row_index >= self.width
                    or jump_col_index < 0
                    or jump_col_index >= self.width
                ):
                    continue

                jumped_space = self._grid[jump_row_index][jump_col_index]
                if jumped_space.piece is None:
                    jump_queue.append(jumped_space)

        # jumps
        checked_spaces: list[HalmaBoardSpace] = [piece.space]
        while len(jump_queue) > 0:
            space = jump_queue.popleft()

            for delta_row in [-1, 0, 1]:
                new_row_index = space.row_index + delta_row
                if new_row_index >= self.width or new_row_index < 0:
                    continue

                for delta_col in [-1, 0, 1]:
                    new_col_index = space.col_index + delta_col
                    if delta_row == 0 and delta_col == 0:
                        continue
                    if new_col_index >= self.width or new_col_index < 0:
                        continue

                    jumped_over_space = self._grid[new_row_index][new_col_index]
                    if jumped_over_space.piece is None:
                        continue

                    jump_row_index = new_row_index + delta_row
                    jump_col_index = new_col_index + delta_col
                    if (
                        jump_row_index < 0 
                        or jump_row_index >= self.width
                        or jump_col_index < 0
                        or jump_col_index >= self.width
                    ):
                        continue

                    jumped_space = self._grid[jump_row_index][jump_col_index]

                    if jumped_space.piece is None and jumped_space not in checked_spaces:
                        jump_queue.append(jumped_space)

            checked_spaces.append(space)
            if space not in possible_moves:
                possible_moves.append(space)

        # return and only get forward moves
        curr_score = self._get_score(piece.color, piece.space)

        def is_forward(move: HalmaBoardSpace) -> bool:
            enemy_color = (
                HalmaColor.RED
                if piece.color == HalmaColor.GREEN
                else HalmaColor.GREEN
            )

            enemy_camp_spaces = self._get_camp_spaces(enemy_color)
            move_score = self._get_score(piece.color, move)

            if piece.space in enemy_camp_spaces:
                return move in enemy_camp_spaces

            return move_score > curr_score

        return list(filter(is_forward, possible_moves))
    
    def _get_all_possible_moves(
        self,
        player: HalmaColor
    ) -> list[tuple[HalmaPiece, HalmaBoardSpace]]:
        moves = []

        for row in self._grid:
            for space in row:
                if space.piece is None:
                    continue

                piece = space.piece

                if piece.color != player:
                    continue

                possible_moves = self._get_possible_moves(piece)

                for destination in possible_moves:
                    moves.append((piece, destination))

        return moves
    
    def _hide_possible_moves(self):
        if self.possible_move_ids is None:
            return

        for tk_id in self.possible_move_ids:
            self.tk_canvas.delete(tk_id)

        self.possible_move_ids = None

    def _move_piece(
        self,
        piece:        HalmaPiece,
        space:        HalmaBoardSpace,
    ):
        assert space.piece is None, "Cannot move to a non-empty square"
        assert self.tk_canvas is not None

        piece.space.piece = None

        space.piece = piece
        piece.space = space
        top_left_x = space.col_index * self.box_width
        top_left_y = space.row_index * self.box_width
        self.tk_canvas.coords(
            piece.tk_id,
            top_left_x + (self.box_width / 2 - self.piece_radius),
            top_left_y + (self.box_width / 2 - self.piece_radius),
            top_left_x + (self.box_width / 2 + self.piece_radius),
            top_left_y + (self.box_width / 2 + self.piece_radius),
        )

        self.tk_canvas.tag_raise(piece.tk_id)

    def _simulate_move(
        self,
        piece: HalmaPiece,
        space: HalmaBoardSpace
    ) -> None:
        piece.space.piece = None
        space.piece = piece
        piece.space = space

    def _undo_simulated_move(
        self,
        piece: HalmaPiece,
        original_space: HalmaBoardSpace,
        destination_space: HalmaBoardSpace
    ) -> None:
        destination_space.piece = None
        original_space.piece = piece
        piece.space = original_space

    def _execute_ai_turn(self) -> None:
        if self.game_over or self.curr_turn != HalmaColor.RED:
            return

        # calculate the best move in a background thread
        best_move = self._get_best_move(HalmaColor.RED)

        # schedule updates on the main thread
        # makes this stuff thread-safe
        if self.tk_root is not None:
            self.tk_root.after(
                0,
                lambda: self._finish_ai_turn(best_move)
            )


    def _finish_ai_turn(
        self,
        best_move: tuple[HalmaPiece, HalmaBoardSpace] | None
    ) -> None:
        if self.game_over or self.curr_turn != HalmaColor.RED:
            return

        if best_move is None:
            self._end_game("Red has no available moves!")
            return

        piece, destination = best_move

        self._move_piece(piece, destination)

        self.curr_turn = HalmaColor.GREEN
        self.turn_time_left = float(self.turn_time)
        self.last_timer_update = time.monotonic()

        self._update_display()
        self._check_for_win(self.tk_root)
        
if __name__ == "__main__":
    assert len(sys.argv) == 5

    # board size
    board_size: HalmaBoardSize
    assert int(sys.argv[1]) in [8, 10, 16]

    match int(sys.argv[1]):
        case 8:
            board_size = HalmaBoardSize.SMALL
        case 10:
            board_size = HalmaBoardSize.MEDIUM
        case 16:
            board_size = HalmaBoardSize.LARGE

    # move time
    move_time: int = int(sys.argv[2])
    assert move_time > 0

    # manual vs ai
    assert sys.argv[3] in ["manual", "ai"]
    use_ai: bool = sys.argv[3] == "ai"

    # min-max vs. alpha-beta
    assert sys.argv[4] in ["alpha-beta", "min-max"]
    use_alpha_beta: bool = sys.argv[4] == "alpha-beta"

    # create and display
    board = HalmaBoard(board_size, move_time, use_ai, use_alpha_beta)
    board.display()
