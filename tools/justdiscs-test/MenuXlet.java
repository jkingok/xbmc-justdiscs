import java.awt.AlphaComposite;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.event.KeyEvent;
import java.awt.event.KeyListener;

import javax.media.ControllerEvent;
import javax.media.ControllerListener;
import javax.media.EndOfMediaEvent;
import javax.media.Manager;
import javax.media.Player;
import javax.tv.xlet.Xlet;
import javax.tv.xlet.XletContext;

import org.bluray.net.BDLocator;
import org.davic.media.MediaLocator;
import org.havi.ui.HComponent;
import org.havi.ui.HScene;
import org.havi.ui.HSceneFactory;

/** BD-J version of the test disc's menu. The background video is playlist 0. */
public class MenuXlet extends HComponent implements Xlet, KeyListener, ControllerListener {
    private static final String[] LABELS = {"Play", "Chapter 2", "Title 2"};
    private static final String[] TARGETS = {"00001", "00001.MARK:00001", "00002"};
    private static final int X = 610, Y = 380, W = 700, H = 130, STEP = 180;

    private HScene scene;
    private Player player;
    private int selected;
    private boolean menu;

    public void initXlet(XletContext context) {
        scene = HSceneFactory.getInstance().getDefaultHScene();
        scene.setLayout(new BorderLayout());
        scene.add(this, BorderLayout.CENTER);
        scene.addKeyListener(this);
        scene.validate();
    }

    public void startXlet() {
        showMenu();
    }

    public void pauseXlet() {
    }

    public void destroyXlet(boolean unconditional) {
        if (player != null)
            player.close();
        scene.setVisible(false);
        HSceneFactory.getInstance().dispose(scene);
    }

    private void showMenu() {
        menu = true;
        play("00000");
        scene.setVisible(true);
        scene.requestFocus();
        repaint();
    }

    private void play(String target) {
        try {
            if (player != null) {
                player.removeControllerListener(this);
                player.stop();
                player.close();
            }
            player = Manager.createPlayer(new MediaLocator(new BDLocator("bd://PLAYLIST:" + target)));
            player.addControllerListener(this);
            player.start();
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    public void controllerUpdate(ControllerEvent event) {
        if (event instanceof EndOfMediaEvent && !menu)
            showMenu();
    }

    public void keyPressed(KeyEvent event) {
        if (!menu)
            return;
        int key = event.getKeyCode();
        if (key == KeyEvent.VK_UP)
            selected = (selected + LABELS.length - 1) % LABELS.length;
        else if (key == KeyEvent.VK_DOWN)
            selected = (selected + 1) % LABELS.length;
        else if (key == KeyEvent.VK_ENTER) {
            menu = false;
            scene.setVisible(false);
            play(TARGETS[selected]);
            return;
        }
        repaint();
    }

    public void keyReleased(KeyEvent event) {
    }

    public void keyTyped(KeyEvent event) {
    }

    public void paint(Graphics graphics) {
        Graphics2D g = (Graphics2D) graphics;
        g.setComposite(AlphaComposite.Src);
        g.setColor(new Color(0, 0, 0, 0));
        g.fillRect(0, 0, getWidth(), getHeight());
        g.setComposite(AlphaComposite.SrcOver);
        g.setFont(new Font("SansSerif", Font.PLAIN, 60));
        for (int i = 0; i < LABELS.length; i++) {
            g.setColor(i == selected ? new Color(200, 160, 0) : new Color(60, 60, 60));
            g.fillRect(X, Y + i * STEP, W, H);
            g.setColor(Color.white);
            g.drawString(LABELS[i], X + 40, Y + i * STEP + 85);
        }
        g.drawString("BD-J menu, Java " + System.getProperty("java.version"), X, 300);
    }
}
