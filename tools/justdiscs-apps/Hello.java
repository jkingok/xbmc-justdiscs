import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.event.KeyEvent;
import java.awt.event.KeyListener;

import javax.media.Manager;
import javax.media.Player;
import javax.tv.xlet.Xlet;
import javax.tv.xlet.XletContext;

import org.bluray.net.BDLocator;
import org.davic.media.MediaLocator;
import org.havi.ui.HComponent;
import org.havi.ui.HScene;
import org.havi.ui.HSceneFactory;

/** The smallest useful disc program: a text that the arrow keys move, and a count of Enter presses. */
public class Hello extends HComponent implements Xlet, KeyListener {
    private HScene scene;
    private Player background;
    private int x = 600, y = 540, presses;

    /** Called once. The scene is the full screen. */
    public void initXlet(XletContext context) {
        scene = HSceneFactory.getInstance().getDefaultHScene();
        scene.setLayout(new BorderLayout());
        scene.add(this, BorderLayout.CENTER);
        scene.addKeyListener(this);
        scene.validate();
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
        if (background != null)
            background.close();
        scene.setVisible(false);
        HSceneFactory.getInstance().dispose(scene);
    }

    public void keyPressed(KeyEvent event) {
        switch (event.getKeyCode()) {
            case KeyEvent.VK_LEFT: x -= 40; break;
            case KeyEvent.VK_RIGHT: x += 40; break;
            case KeyEvent.VK_UP: y -= 40; break;
            case KeyEvent.VK_DOWN: y += 40; break;
            case KeyEvent.VK_ENTER: presses++; break;
            default: return;
        }
        repaint();
    }

    public void keyReleased(KeyEvent event) {
    }

    public void keyTyped(KeyEvent event) {
    }

    public void paint(Graphics g) {
        g.setColor(new Color(0, 60, 90));
        g.fillRect(0, 0, getWidth(), getHeight());
        g.setColor(Color.white);
        g.setFont(new Font("SansSerif", Font.BOLD, 72));
        g.drawString("Hello from a disc! Enter: " + presses, x, y);
    }
}
