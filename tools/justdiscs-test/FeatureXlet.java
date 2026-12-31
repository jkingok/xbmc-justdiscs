import java.awt.AlphaComposite;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Image;
import java.awt.MediaTracker;
import java.awt.Toolkit;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.net.Socket;
import java.rmi.Remote;
import java.rmi.RemoteException;
import java.security.MessageDigest;
import java.text.DateFormat;
import java.text.NumberFormat;
import java.util.Date;
import java.util.Locale;
import java.util.Vector;

import javax.media.Manager;
import javax.media.Player;
import javax.media.Time;
import javax.tv.util.TVTimer;
import javax.tv.util.TVTimerSpec;
import javax.tv.util.TVTimerWentOffEvent;
import javax.tv.util.TVTimerWentOffListener;
import javax.tv.xlet.Xlet;
import javax.tv.xlet.XletContext;

import org.bluray.net.BDLocator;
import org.bluray.ui.AnimationParameters;
import org.bluray.ui.ImageFrameAccurateAnimation;
import org.davic.media.MediaLocator;
import org.dvb.event.EventManager;
import org.dvb.event.UserEvent;
import org.dvb.event.UserEventListener;
import org.dvb.event.UserEventRepository;
import org.dvb.io.ixc.IxcRegistry;
import org.dvb.ui.DVBBufferedImage;
import org.dvb.ui.FontFactory;
import org.havi.ui.HComponent;
import org.havi.ui.HGraphicButton;
import org.havi.ui.HScene;
import org.havi.ui.HSceneFactory;
import org.havi.ui.HStaticText;

/**
 * Runs what commercial BD-J menus use, once, and logs a "BDJ-CHECK" line for each part.
 * The results also appear on screen. Images and the font come from the jar.
 */
public class FeatureXlet extends HComponent implements Xlet, Runnable {
    private interface Check {
        String run() throws Exception;
    }

    public interface Echo extends Remote {
        String echo(String text) throws RemoteException;
    }

    private final Vector lines = new Vector();
    private XletContext context;
    private HScene scene;
    private Player player;
    private Font font;
    private int failed;

    private Image png, animation;
    private int frame, painted;
    private boolean animating;

    public void initXlet(XletContext xletContext) {
        context = xletContext;
        scene = HSceneFactory.getInstance().getDefaultHScene();
        scene.setLayout(new BorderLayout());
        scene.add(this, BorderLayout.CENTER);
        scene.validate();
    }

    public void startXlet() {
        scene.setVisible(true);
        scene.requestFocus();
        new Thread(this).start();
    }

    public void pauseXlet() {
    }

    public void destroyXlet(boolean unconditional) {
        if (player != null)
            player.close();
        scene.setVisible(false);
        HSceneFactory.getInstance().dispose(scene);
    }

    private void check(String name, Check check) {
        long start = System.currentTimeMillis();
        String result, detail;
        try {
            detail = check.run();
            result = "ok  ";
        } catch (Throwable e) {
            e.printStackTrace();
            detail = e.toString();
            result = "FAIL";
            failed++;
        }
        report(result + " " + name + ", " + (System.currentTimeMillis() - start) + " ms, " + detail);
    }

    private void report(String line) {
        System.err.println("BDJ-CHECK " + line);
        lines.add(line);
        repaint();
    }

    private static void expect(boolean ok, String what) {
        if (!ok)
            throw new RuntimeException(what);
    }

    private Image load(String name) throws InterruptedException {
        Image image = Toolkit.getDefaultToolkit().createImage(FeatureXlet.class.getResource(name));
        MediaTracker tracker = new MediaTracker(this);
        tracker.addImage(image, 0);
        tracker.waitForAll();
        expect(!tracker.isErrorAny(), "can't decode " + name);
        return image;
    }

    /** The picture is orange on its left half; its right half is blue. */
    private String picture(String name, int tolerance) throws InterruptedException {
        Image image = load(name);
        expect(image.getWidth(null) == 1280 && image.getHeight(null) == 720, "size " + image.getWidth(null));
        DVBBufferedImage copy = new DVBBufferedImage(640, 360);
        copy.createGraphics().drawImage(image, 0, 0, 640, 360, null);
        near(copy.getRGB(100, 180), 0xffff8000, tolerance);
        near(copy.getRGB(540, 180), 0xff0040c0, tolerance);
        if (name.equals("picture.png"))
            png = image;
        return "1280x720";
    }

    private static void near(int got, int want, int tolerance) {
        for (int shift = 0; shift < 32; shift += 8)
            expect(Math.abs((got >> shift & 255) - (want >> shift & 255)) <= tolerance,
                   "colour " + Integer.toHexString(got) + ", expected " + Integer.toHexString(want));
    }

    public void run() {
        check("play the background video", new Check() {
            public String run() throws Exception {
                player = Manager.createPlayer(new MediaLocator(new BDLocator("bd://PLAYLIST:00001")));
                player.start();
                Thread.sleep(2000);
                double at = player.getMediaTime().getSeconds();
                expect(at > 0, "media time " + at);
                expect(player.getControls().length > 0, "no controls");
                return player.getControls().length + " controls, at " + at + " s";
            }
        });
        check("PNG", new Check() {
            public String run() throws Exception {
                return picture("picture.png", 2);
            }
        });
        check("JPEG", new Check() {
            public String run() throws Exception {
                return picture("picture.jpg", 12);
            }
        });
        check("GIF", new Check() {
            public String run() throws Exception {
                return picture("picture.gif", 24);
            }
        });
        check("half-transparent drawing", new Check() {
            public String run() throws Exception {
                DVBBufferedImage image = new DVBBufferedImage(64, 64);
                Graphics2D g = (Graphics2D) image.createGraphics();
                g.setColor(Color.white);
                g.fillRect(0, 0, 64, 64);
                g.setComposite(AlphaComposite.getInstance(AlphaComposite.SRC_OVER, 0.5f));
                g.setColor(Color.black);
                g.fillRect(0, 0, 32, 64);
                near(image.getRGB(10, 10), 0xff808080, 3);
                near(image.getRGB(50, 10), 0xffffffff, 0);
                return "SrcOver";
            }
        });
        check("the disc's own font", new Check() {
            public String run() throws Exception {
                FontFactory factory = new FontFactory(FeatureXlet.class.getResource("font.ttf"));
                font = factory.createFont("DejaVu Sans", Font.PLAIN, 30);
                int width = getFontMetrics(font).stringWidth("Blu-ray menu");
                expect(width > 120 && width < 240, "width " + width);
                return "width " + width;
            }
        });
        check("saved data", new Check() {
            public String run() throws Exception {
                File dir = new File(System.getProperty("dvb.persistent.root") + File.separator +
                                    context.getXletProperty("dvb.org.id") + File.separator +
                                    context.getXletProperty("dvb.app.id"));
                expect(dir.isDirectory() || dir.mkdirs(), "can't make " + dir);
                File file = new File(dir, "bookmark");
                FileOutputStream out = new FileOutputStream(file);
                out.write(42);
                out.close();
                FileInputStream in = new FileInputStream(file);
                int value = in.read();
                in.close();
                expect(value == 42 && file.delete(), "read " + value);
                return "write, read, delete";
            }
        });
        check("a file on the disc", new Check() {
            public String run() throws Exception {
                FileInputStream in = new FileInputStream(System.getProperty("bluray.vfs.root") +
                                                         "/BDMV/index.bdmv");
                int value = in.read();
                in.close();
                expect(value == 'I', "read " + value);
                return "index.bdmv";
            }
        });
        check("ending the player", new Check() {
            public String run() {
                try {
                    System.exit(1);
                } catch (SecurityException e) {
                    return "denied";
                }
                throw new IllegalStateException("not denied");
            }
        });
        check("a picture animation", new Check() {
            public String run() throws Exception {
                Image[] images = {new DVBBufferedImage(8, 8), new DVBBufferedImage(8, 8)};
                AnimationParameters params = new AnimationParameters();
                params.scaleFactor = 1;
                params.repeatCount = new int[] {9, 9};
                ImageFrameAccurateAnimation animation = ImageFrameAccurateAnimation.getInstance(
                    images, new Dimension(8, 8), params, ImageFrameAccurateAnimation.PLAY_ONCE);
                animation.start();
                Thread.sleep(200);
                int early = animation.getPosition();
                Thread.sleep(400);
                int late = animation.getPosition();
                animation.destroy();
                expect(early == 0 && late == 1, "pictures " + early + " and " + late);
                return "held each picture";
            }
        });
        check("timers", new Check() {
            private int count;

            public String run() throws Exception {
                TVTimerSpec spec = new TVTimerSpec();
                spec.setDelayTime(50);
                spec.setRepeat(true);
                spec.addTVTimerWentOffListener(new TVTimerWentOffListener() {
                    public void timerWentOff(TVTimerWentOffEvent event) {
                        count++;
                    }
                });
                TVTimer timer = TVTimer.getTimer();
                spec = timer.scheduleTimerSpec(spec);
                Thread.sleep(1000);
                timer.deschedule(spec);
                expect(count >= 5, count + " ticks");
                return count + " ticks in 1 s";
            }
        });
        check("remote control events", new Check() {
            public String run() throws Exception {
                UserEventRepository keys = new UserEventRepository("keys");
                keys.addAllArrowKeys();
                keys.addAllColourKeys();
                UserEventListener listener = new UserEventListener() {
                    public void userEventReceived(UserEvent event) {
                    }
                };
                EventManager.getInstance().addUserEventListener(listener, keys);
                EventManager.getInstance().removeUserEventListener(listener);
                return keys.getUserEvent().length + " events";
            }
        });
        check("HAVi buttons", new Check() {
            public String run() throws Exception {
                HStaticText text = new HStaticText("text", 1500, 900, 200, 60);
                HGraphicButton button = new HGraphicButton(png, 1500, 800, 100, 60);
                scene.add(text);
                scene.add(button);
                button.requestFocus();
                Thread.sleep(200);
                scene.remove(text);
                scene.remove(button);
                return "added and removed";
            }
        });
        check("calls between applications", new Check() {
            public String run() throws Exception {
                IxcRegistry.bind(context, "echo", new Echo() {
                    public String echo(String text) {
                        return text;
                    }
                });
                expect(IxcRegistry.list(context).length == 1, "not listed");
                IxcRegistry.unbind(context, "echo");
                return "bound and listed";
            }
        });
        check("dates, numbers and languages", new Check() {
            public String run() throws Exception {
                String date = DateFormat.getDateInstance(DateFormat.LONG, Locale.FRANCE).format(new Date(0));
                String number = NumberFormat.getInstance(Locale.GERMANY).format(1234.5);
                return date + ", " + number;
            }
        });
        check("text encodings", new Check() {
            public String run() throws Exception {
                String text = "\u3042\u00e9";
                String[] names = {"UTF-8", "UTF-16BE", "Shift_JIS", "ISO-8859-1"};
                for (int i = 0; i < names.length; i++) {
                    String part = i == 3 ? text.substring(1) : i == 2 ? text.substring(0, 1) : text;
                    expect(new String(part.getBytes(names[i]), names[i]).equals(part), names[i]);
                }
                return names.length + " encodings";
            }
        });
        check("checksums", new Check() {
            public String run() throws Exception {
                MessageDigest.getInstance("MD5").digest(new byte[1]);
                byte[] sha1 = MessageDigest.getInstance("SHA-1").digest("abc".getBytes("UTF-8"));
                expect((sha1[0] & 255) == 0xa9 && (sha1[19] & 255) == 0x9d, "wrong SHA-1");
                return "MD5, SHA-1";
            }
        });
        check("network", new Check() {
            public String run() throws Exception {
                Socket player = new Socket("127.0.0.1", 9090);
                player.getOutputStream().write("{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"JSONRPC.Ping\"}".getBytes("UTF-8"));
                int got = player.getInputStream().read();
                player.close();
                expect(got == '{', "read " + got);
                return "the player answers on its JSON-RPC port";
            }
        });
        check("seek in the video", new Check() {
            public String run() throws Exception {
                player.setMediaTime(new Time(20.0));
                Thread.sleep(1500);
                double at = player.getMediaTime().getSeconds();
                expect(at >= 19 && at < 25, "at " + at);
                return "at " + at + " s";
            }
        });
        animation = png;
        speed("animation, 640x360", 640, 360);
        speed("animation, full screen", 1920, 1080);
        report((failed == 0 ? "ok  " : "FAIL") + " finished, " + failed + " failed");
    }

    private void speed(String name, final int width, final int height) {
        check(name, new Check() {
            public String run() throws Exception {
                synchronized (FeatureXlet.this) {
                    painted = 0;
                    animating = true;
                }
                long start = System.currentTimeMillis();
                while (System.currentTimeMillis() - start < 5000) {
                    int before = painted;
                    frame++;
                    repaint(0, 0, width, height);
                    while (painted == before && System.currentTimeMillis() - start < 8000)
                        Thread.sleep(1);
                }
                animating = false;
                expect(painted > 0, "nothing painted");
                return Math.round(painted * 10000.0 / (System.currentTimeMillis() - start)) / 10.0 +
                       " frames a second";
            }
        });
    }

    public void paint(Graphics graphics) {
        Graphics2D g = (Graphics2D) graphics;
        g.setComposite(AlphaComposite.Src);
        g.setColor(new Color(0, 0, 0, 96));
        g.fillRect(0, 0, getWidth(), getHeight());
        g.setComposite(AlphaComposite.SrcOver);
        if (animating) {
            g.drawImage(animation, frame * 7 % 300, 20, 320, 180, null);
            g.setComposite(AlphaComposite.getInstance(AlphaComposite.SRC_OVER, 0.5f));
            g.drawImage(animation, 100, 100, null);
        } else {
            g.setFont(font != null ? font : new Font("SansSerif", Font.PLAIN, 30));
            g.setColor(Color.white);
            for (int i = 0; i < lines.size(); i++)
                g.drawString((String) lines.get(i), 80, 80 + i * 44);
        }
        painted++;
    }
}
