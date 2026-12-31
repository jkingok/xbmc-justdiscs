import java.awt.AlphaComposite;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.Toolkit;
import java.awt.event.KeyEvent;
import java.awt.event.KeyListener;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.Random;
import java.util.Vector;

import javax.media.Manager;
import javax.media.Player;
import javax.tv.xlet.Xlet;
import javax.tv.xlet.XletContext;

import org.bluray.net.BDLocator;
import org.davic.media.MediaLocator;
import org.dvb.ui.DVBBufferedImage;
import org.havi.ui.HComponent;
import org.havi.ui.HScene;
import org.havi.ui.HSceneFactory;

/**
 * A word puzzle for one to three players. Spin the wheel for a value, guess a consonant,
 * buy vowels, and solve the puzzle. Arrow keys and Enter do everything.
 *
 * Players have no fast Java, so each change repaints only its own part of the screen.
 */
public class WordWheel extends HComponent implements Xlet, KeyListener, Runnable {
    // Parts of the 1920x1080 screen
    private static final Rectangle BOARD = new Rectangle(300, 40, 1320, 460);
    private static final Rectangle WHEEL = new Rectangle(80, 510, 500, 530);
    private static final Rectangle MESSAGE = new Rectangle(640, 520, 1220, 80);
    private static final Rectangle LETTERS = new Rectangle(640, 610, 1220, 190);
    private static final Rectangle BUTTONS = new Rectangle(640, 810, 1220, 90);
    private static final Rectangle SCORES = new Rectangle(640, 915, 1220, 125);
    private static final int COLUMNS = 14, ROWS = 4;

    private static final Color BACK = new Color(16, 32, 48), PANEL = new Color(36, 60, 84);
    private static final Color FOCUS = new Color(255, 200, 40), DIM = new Color(90, 110, 130);
    private static final Color TILE = new Color(240, 240, 230), INK = new Color(20, 24, 32);
    private static final Color[] WEDGES = {new Color(0, 122, 135), new Color(196, 78, 40),
        new Color(74, 96, 176), new Color(120, 130, 40)};

    private static final int BUST = -1, SKIP = 0;
    private static final int[] VALUES = {150, 400, 250, BUST, 700, 200, 350, 550,
        SKIP, 300, 800, 100, 450, 1200, 200, 600};
    private static final double STEP = 2 * Math.PI / VALUES.length;
    private static final int RADIUS = 250, HUB = 70;
    private static final int VOWEL_PRICE = 250, SOLVE_PRIZE = 500, SPIN_MS = 4000;

    // What the arrow keys and Enter work on
    private static final int TITLE = 0, ACTION = 1, SPINNING = 2, CONSONANT = 3, VOWEL = 4, SOLVE = 5, WON = 6;

    private final Random random = new Random();
    private final Vector puzzles = new Vector();
    private final Object painting = new Object();
    private Vector unused = new Vector();
    private HScene scene;
    private Player background;
    private DVBBufferedImage wheel;
    private Thread spinner;
    private volatile boolean stopped;

    private int state = TITLE, players = 1, player;
    private final int[] scores = new int[3];
    private String category = "", message = "";
    private String[] rows = new String[0];
    private String answer = "";
    private final boolean[] used = new boolean[26];
    private StringBuffer typed = new StringBuffer(); // the letters of an attempt to solve
    private int letter, button, value;
    private double angle;
    private int painted;

    public void initXlet(XletContext context) {
        scene = HSceneFactory.getInstance().getDefaultHScene();
        scene.setLayout(new BorderLayout());
        scene.add(this, BorderLayout.CENTER);
        scene.addKeyListener(this);
        scene.validate();
        readPuzzles();
        wheel = new DVBBufferedImage(WHEEL.width, WHEEL.height);
        drawWheel();
    }

    public void startXlet() {
        try {
            background = Manager.createPlayer(new MediaLocator(new BDLocator("bd://PLAYLIST:00000")));
            background.start();
        } catch (Exception e) {
            e.printStackTrace();
        }
        scene.setVisible(true);
        scene.requestFocus();
    }

    public void pauseXlet() {
    }

    public void destroyXlet(boolean unconditional) {
        stopped = true;
        synchronized (painting) {
            painting.notifyAll();
        }
        if (background != null)
            background.close();
        scene.setVisible(false);
        HSceneFactory.getInstance().dispose(scene);
    }

    private void readPuzzles() {
        try {
            BufferedReader in = new BufferedReader(new InputStreamReader(
                WordWheel.class.getResourceAsStream("puzzles.txt"), "UTF-8"));
            for (String line = in.readLine(); line != null; line = in.readLine())
                if (line.indexOf('|') > 0)
                    puzzles.add(line);
            in.close();
        } catch (IOException e) {
            e.printStackTrace();
        }
    }

    // --- The game -----------------------------------------------------------

    private void newGame() {
        for (int i = 0; i < scores.length; i++)
            scores[i] = 0;
        player = 0;
        newPuzzle();
    }

    private void newPuzzle() {
        if (unused.isEmpty())
            unused = new Vector(puzzles);
        String line = (String) unused.remove(random.nextInt(unused.size()));
        category = line.substring(0, line.indexOf('|'));
        answer = line.substring(line.indexOf('|') + 1);
        rows = wrap(answer);
        for (int i = 0; i < used.length; i++)
            used[i] = false;
        letter = 0;
        log("puzzle: " + answer);
        turn(name() + ", spin the wheel");
        repaint();
    }

    private static String[] wrap(String text) {
        Vector lines = new Vector();
        while (text.length() > COLUMNS) {
            int cut = text.lastIndexOf(' ', COLUMNS);
            if (cut < 0)
                cut = COLUMNS;
            lines.add(text.substring(0, cut));
            text = text.substring(cut).trim();
        }
        lines.add(text);
        return (String[]) lines.toArray(new String[lines.size()]);
    }

    private String name() {
        return "Player " + (player + 1);
    }

    private void log(String text) {
        System.err.println("WORDWHEEL " + text);
    }

    private void say(String text) {
        message = text;
        log(text);
        repaint(MESSAGE);
    }

    private static boolean vowel(int index) {
        return "AEIOU".indexOf('A' + index) >= 0;
    }

    private static boolean isLetter(char c) {
        return c >= 'A' && c <= 'Z';
    }

    /** Whether the puzzle still hides a vowel, or a consonant. */
    private boolean hidden(boolean vowels) {
        for (int i = 0; i < answer.length(); i++) {
            char c = answer.charAt(i);
            if (isLetter(c) && !used[c - 'A'] && vowel(c - 'A') == vowels)
                return true;
        }
        return false;
    }

    private void turn(String text) {
        state = ACTION;
        button = canPress(0) ? 0 : 2;
        say(text);
        repaintPanel();
    }

    private void nextPlayer(String text) {
        player = (player + 1) % players;
        turn(text + (players > 1 ? " " + name() + "'s turn" : " Try again"));
    }

    private void repaintPanel() {
        repaint(LETTERS);
        repaint(BUTTONS);
        repaint(SCORES);
    }

    private String[] labels() {
        switch (state) {
            case SOLVE: return new String[] {"Delete", "Give up"};
            case WON: return new String[] {"Next puzzle", "New game"};
            default: return new String[] {"Spin", "Vowel (" + VOWEL_PRICE + ")", "Solve"};
        }
    }

    private boolean canPress(int index) {
        if (state != ACTION)
            return state == SOLVE || state == WON;
        return index == 2 || (index == 0 ? hidden(false) : hidden(true) && scores[player] >= VOWEL_PRICE);
    }

    private boolean canPick(int index) {
        return !used[index] && (state == SOLVE || (state == CONSONANT && !vowel(index)) ||
                                (state == VOWEL && vowel(index)));
    }

    private void pickFrom(int newState, String text) {
        state = newState;
        button = -1; // the letters have the focus
        for (letter = 0; !canPick(letter); letter++)
            ;
        say(text);
        repaintPanel();
    }

    private void press() {
        if (state == WON) {
            if (button == 0) {
                player = (player + 1) % players;
                newPuzzle();
            } else {
                state = TITLE;
                repaint();
            }
        } else if (state == SOLVE) {
            if (button == 0 && typed.length() > 0) {
                typed.setLength(typed.length() - 1);
                repaint(BOARD);
            } else if (button == 1) {
                typed.setLength(0);
                repaint(BOARD);
                turn(name() + ", choose");
            }
        } else if (button == 0) {
            state = SPINNING;
            say("Spinning...");
            repaintPanel();
            spinner = new Thread(this);
            spinner.start();
        } else if (button == 1) {
            scores[player] -= VOWEL_PRICE;
            value = 0;
            pickFrom(VOWEL, "Choose a vowel");
        } else {
            typed.setLength(0);
            pickFrom(SOLVE, "Fill in the missing letters");
            repaint(BOARD);
        }
    }

    private void pick() {
        char c = (char) ('A' + letter);
        if (state == SOLVE) {
            typed.append(c);
            repaint(BOARD);
            if (typed.length() == blanks())
                solve();
            return;
        }
        used[letter] = true;
        int count = 0;
        for (int i = 0; i < answer.length(); i++)
            if (answer.charAt(i) == c)
                count++;
        scores[player] += count * value;
        if (count == 0) {
            nextPlayer("No " + c + ".");
        } else {
            repaint(BOARD);
            String found = count + " x " + c + (value > 0 ? ", " + count * value + " points" : "");
            if (hidden(true) || hidden(false))
                turn(found);
            else
                won(found + ". Puzzle complete!");
        }
    }

    private int blanks() {
        int n = 0;
        for (int i = 0; i < answer.length(); i++)
            if (isLetter(answer.charAt(i)) && !used[answer.charAt(i) - 'A'])
                n++;
        return n;
    }

    private void solve() {
        boolean right = true;
        for (int i = 0, n = 0; i < answer.length(); i++) {
            char c = answer.charAt(i);
            if (isLetter(c) && !used[c - 'A'])
                right &= typed.charAt(n++) == c;
        }
        typed.setLength(0);
        repaint(BOARD);
        if (right) {
            for (int i = 0; i < used.length; i++)
                used[i] = true;
            won("Solved! " + SOLVE_PRIZE + " points for " + name());
        } else {
            nextPlayer("That's not it.");
        }
    }

    private void won(String text) {
        scores[player] += SOLVE_PRIZE;
        state = WON;
        button = 0;
        say(text);
        repaintPanel();
    }

    /** Spins the wheel: it slows down evenly and stops anywhere but on a line. */
    public void run() {
        double from = angle;
        double wedge = random.nextInt(VALUES.length) + 0.15 + 0.7 * random.nextDouble();
        double turns = 3 * 2 * Math.PI + (wedge * STEP - from) % (2 * Math.PI);
        long start = System.currentTimeMillis();
        int frames = 0;
        for (double t = 0; t < 1 && !stopped; frames++) {
            t = Math.min(1, (System.currentTimeMillis() - start) / (double) SPIN_MS);
            angle = from + turns * (1 - (1 - t) * (1 - t) * (1 - t));
            synchronized (painting) {
                drawWheel();
                int before = painted;
                repaint(WHEEL);
                try {
                    while (painted == before && !stopped)
                        painting.wait(1000);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }
        if (stopped)
            return;
        long took = System.currentTimeMillis() - start;
        log("spin: " + frames + " frames in " + took + " ms, " + frames * 10000 / took / 10.0 + " a second");
        value = VALUES[pointed()];
        if (value == BUST) {
            scores[player] = 0;
            nextPlayer("Bust! All points lost.");
        } else if (value == SKIP) {
            nextPlayer("Turn skipped.");
        } else {
            pickFrom(CONSONANT, value + " points: choose a consonant");
        }
    }

    /** The wedge under the pointer, which is at the top. */
    private int pointed() {
        double at = angle % (2 * Math.PI);
        return (int) (at / STEP) % VALUES.length;
    }

    // --- Remote control -----------------------------------------------------

    public void keyPressed(KeyEvent event) {
        int key = event.getKeyCode();
        int dx = key == KeyEvent.VK_LEFT ? -1 : key == KeyEvent.VK_RIGHT ? 1 : 0;
        int dy = key == KeyEvent.VK_UP ? -1 : key == KeyEvent.VK_DOWN ? 1 : 0;
        boolean enter = key == KeyEvent.VK_ENTER;
        if (state == SPINNING || dx == 0 && dy == 0 && !enter)
            return;
        if (state == TITLE) {
            if (enter)
                newGame();
            else
                players = Math.max(1, Math.min(3, players + dx - dy));
            repaint();
        } else if (button < 0) {
            if (enter)
                pick();
            else
                moveLetter(dx, dy);
        } else if (enter) {
            press();
        } else if (dy < 0 && state == SOLVE) {
            button = -1;
            repaintPanel();
        } else if (dx != 0) {
            int next = button + dx;
            while (next >= 0 && next < labels().length && !canPress(next))
                next += dx;
            if (next >= 0 && next < labels().length)
                button = next;
            repaint(BUTTONS);
        }
    }

    private void moveLetter(int dx, int dy) {
        if (dx != 0) {
            do
                letter = (letter + dx + 26) % 26;
            while (!canPick(letter));
        } else {
            int other = dy > 0 == letter < 13 ? otherRow(dy > 0 ? 13 : 0) : -1;
            if (other >= 0) {
                letter = other;
            } else if (dy > 0 && state == SOLVE) {
                button = 0;
                repaint(BUTTONS);
            }
        }
        repaint(LETTERS);
    }

    /** The nearest free letter in the row that starts at the given one, or -1. */
    private int otherRow(int row) {
        for (int d = 0; d < 26; d++) {
            int at = letter % 13 + ((d & 1) == 0 ? d / 2 : -(d + 1) / 2);
            if (at >= 0 && at < 13 && canPick(row + at))
                return row + at;
        }
        return -1;
    }

    public void keyReleased(KeyEvent event) {
    }

    public void keyTyped(KeyEvent event) {
    }

    // --- Drawing ------------------------------------------------------------

    private void repaint(Rectangle r) {
        repaint(r.x, r.y, r.width, r.height);
    }

    private static Font font(int size) {
        return new Font("SansSerif", Font.BOLD, size);
    }

    /** Text in the middle of a box. */
    private static void text(Graphics g, String s, int x, int y, int w, int h, int size) {
        g.setFont(font(size));
        g.drawString(s, x + (w - g.getFontMetrics().stringWidth(s)) / 2, y + h / 2 + size * 36 / 100);
    }

    /**
     * Draws the wheel in strips one pixel high. The lines between the wedges are rays from
     * the centre; the rays of the upper or lower half cross a strip in the order of their angles.
     */
    private void drawWheel() {
        Graphics2D g = (Graphics2D) wheel.createGraphics();
        g.setComposite(AlphaComposite.Src);
        int n = VALUES.length, half = n / 2, cx = WHEEL.width / 2, cy = WHEEL.height - RADIUS;
        g.setColor(BACK);
        g.fillRect(0, 0, WHEEL.width, WHEEL.height);
        // Clockwise angles from the pointer: ray i is at first + i * STEP, between wedges i - 1 and i.
        // The small shift keeps rays off 9 o'clock, where the slope changes its sign.
        double first = -(angle % (2 * Math.PI)) - 1e-6;
        for (int side = 0; side < 2; side++) {
            // The upper half runs from 9 o'clock to 3 o'clock, the lower one from 9 back to 3.
            int direction = side == 0 ? 1 : -1;
            double nine = -Math.PI / 2;
            int ray = side == 0 ? (int) Math.ceil((nine - first) / STEP) : (int) Math.floor((nine - first) / STEP);
            double[] slope = new double[half];
            Color[] colours = new Color[half + 1];
            for (int i = 0; i <= half; i++) {
                int at = ray + i * direction;
                if (i < half)
                    slope[i] = Math.tan(first + at * STEP) * direction;
                colours[i] = colour(side == 0 ? at - 1 : at);
            }
            for (int dy = 0; dy < RADIUS; dy++) {
                double height = dy + 0.5;
                int edge = (int) Math.sqrt(RADIUS * RADIUS - height * height);
                int y = side == 0 ? cy - 1 - dy : cy + dy, x = -edge;
                for (int i = 0; i <= half && x < edge; i++) {
                    int to = i == half ? edge : (int) Math.max(-edge, Math.min(edge, slope[i] * height));
                    if (to > x) {
                        g.setColor(colours[i]);
                        g.fillRect(cx + x, y, to - x, 1);
                        x = to;
                    }
                }
            }
        }
        g.setComposite(AlphaComposite.SrcOver);
        g.setColor(Color.white);
        for (int i = 0; i < n; i++) {
            double at = first + (i + 0.5) * STEP;
            int x = cx + (int) (Math.sin(at) * RADIUS * 0.78), y = cy - (int) (Math.cos(at) * RADIUS * 0.78);
            String label = VALUES[i] == BUST ? "BUST" : VALUES[i] == SKIP ? "SKIP" : String.valueOf(VALUES[i]);
            text(g, label, x - 50, y - 20, 100, 40, VALUES[i] > 0 && VALUES[i] < 1000 ? 34 : 28);
        }
        g.setColor(PANEL);
        g.fillOval(cx - HUB, cy - HUB, 2 * HUB, 2 * HUB);
        g.setColor(FOCUS);
        for (int i = 0; i < 40; i++) // the pointer
            g.fillRect(cx - 20 + i / 2, i, 40 - i, 1);
        g.dispose();
    }

    private static Color colour(int wedge) {
        int i = (wedge % VALUES.length + VALUES.length) % VALUES.length;
        return VALUES[i] > 0 ? WEDGES[i % WEDGES.length] : INK;
    }

    public void paint(Graphics graphics) {
        Graphics2D g = (Graphics2D) graphics;
        Rectangle clip = g.getClipBounds();
        if (clip == null)
            clip = new Rectangle(0, 0, getWidth(), getHeight());
        if (state == TITLE) {
            drawTitle(g);
        } else {
            if (!clip.equals(WHEEL)) {
                g.setColor(BACK);
                g.fillRect(clip.x, clip.y, clip.width, clip.height);
            }
            if (clip.intersects(BOARD))
                drawBoard(g);
            if (clip.intersects(MESSAGE)) {
                g.setColor(Color.white);
                g.setFont(font(44));
                g.drawString(message, MESSAGE.x + 5, MESSAGE.y + 56);
            }
            if (clip.intersects(LETTERS))
                drawLetters(g);
            if (clip.intersects(BUTTONS))
                drawButtons(g);
            if (clip.intersects(SCORES))
                drawScores(g);
        }
        synchronized (painting) {
            if (state != TITLE && clip.intersects(WHEEL)) {
                g.setComposite(AlphaComposite.Src);
                g.drawImage(wheel, WHEEL.x, WHEEL.y, null);
                painted++;
                painting.notifyAll();
            }
        }
        Toolkit.getDefaultToolkit().sync(); // show it now, not at the next pause in the drawing
    }

    private void drawTitle(Graphics g) {
        g.setColor(BACK);
        g.fillRect(0, 0, getWidth(), getHeight());
        String title = "WORDWHEEL";
        for (int i = 0; i < title.length(); i++) {
            g.setColor(WEDGES[i % WEDGES.length]);
            g.fillRect(375 + i * 130, 260, 120, 150);
            g.setColor(Color.white);
            text(g, title.substring(i, i + 1), 375 + i * 130, 260, 120, 150, 100);
        }
        text(g, "Spin the wheel, find the letters, solve the puzzle", 0, 450, 1920, 100, 48);
        for (int i = 0; i < 3; i++) {
            g.setColor(i + 1 == players ? FOCUS : PANEL);
            g.fillRect(480 + i * 330, 620, 300, 120);
            g.setColor(i + 1 == players ? INK : Color.white);
            text(g, (i + 1) + (i == 0 ? " player" : " players"), 480 + i * 330, 620, 300, 120, 48);
        }
        g.setColor(Color.white);
        text(g, "Left and right to choose, Enter to start", 0, 800, 1920, 80, 40);
    }

    private void drawBoard(Graphics g) {
        g.setColor(FOCUS);
        text(g, category, BOARD.x, BOARD.y, BOARD.width, 60, 44);
        int w = 92, h = 98, top = BOARD.y + 66 + (ROWS - rows.length) * h / 2, blank = 0;
        for (int r = 0; r < rows.length; r++) {
            int left = BOARD.x + (BOARD.width - rows[r].length() * w) / 2;
            for (int i = 0; i < rows[r].length(); i++) {
                char c = rows[r].charAt(i);
                if (!isLetter(c))
                    continue;
                boolean open = used[c - 'A'];
                String shown = open ? String.valueOf(c) : "";
                boolean next = false;
                if (!open && state == SOLVE) {
                    if (blank < typed.length())
                        shown = typed.substring(blank, blank + 1);
                    next = blank == typed.length();
                    blank++;
                }
                g.setColor(next ? FOCUS : open ? TILE : shown.length() > 0 ? PANEL : DIM);
                g.fillRect(left + i * w + 3, top + r * h + 3, w - 6, h - 6);
                g.setColor(open ? INK : Color.white);
                if (shown.length() > 0)
                    text(g, shown, left + i * w, top + r * h, w, h, 68);
            }
        }
    }

    private void drawLetters(Graphics g) {
        for (int i = 0; i < 26; i++) {
            int x = LETTERS.x + 12 + i % 13 * 92, y = LETTERS.y + i / 13 * 95;
            boolean focus = button < 0 && i == letter, free = canPick(i);
            g.setColor(focus ? FOCUS : free ? PANEL : BACK);
            g.fillRect(x + 3, y + 3, 86, 86);
            g.setColor(focus ? INK : free ? Color.white : used[i] ? PANEL : DIM);
            text(g, String.valueOf((char) ('A' + i)), x, y, 92, 92, 58);
        }
    }

    private void drawButtons(Graphics g) {
        String[] labels = labels();
        for (int i = 0; i < labels.length; i++) {
            boolean can = canPress(i), focus = can && i == button;
            g.setColor(focus ? FOCUS : can ? PANEL : BACK);
            g.fillRect(BUTTONS.x + 15 + i * 402, BUTTONS.y + 5, 386, 80);
            g.setColor(focus ? INK : can ? Color.white : DIM);
            text(g, labels[i], BUTTONS.x + 15 + i * 402, BUTTONS.y + 5, 386, 80, 44);
        }
    }

    private void drawScores(Graphics g) {
        for (int i = 0; i < players; i++) {
            int x = SCORES.x + 15 + i * 402;
            g.setColor(i == player ? WEDGES[i] : PANEL);
            g.fillRect(x, SCORES.y, 386, 120);
            g.setColor(Color.white);
            text(g, "Player " + (i + 1), x, SCORES.y + 8, 386, 44, 34);
            text(g, String.valueOf(scores[i]), x, SCORES.y + 52, 386, 64, 56);
        }
    }
}
